# Changes since `pipeline-frozen-dev`

Every behaviour change made in `backend/` and `scripts/` after the pipeline
was frozen.

These frozen components are unchanged: `retrieval.py`, `matcher.py`,
`generate.py`, the index, and every constraint record.

`understand.py` has one post-freeze commit (`bb0e4c4a`, 2026-09-24; see #12):
- **What it is:** logging and key bookkeeping only.
- **Why:** provider failures that used to be silent now reach the server log,
  and a key hit by per-minute rate limits recovers without a restart.
- **What it doesn't touch:** no output-affecting line (prompt, model,
  temperature, parsing or validation). Output was verified byte-identical on
  two cached queries.

All changes below live in these files:

- `backend/app/main.py` (the HTTP API)
- `backend/app/postprocess.py` (what happens to results between the frozen
  pipeline and the API response)
- `backend/requirements.txt`
- `scripts/evaluate_generate.py`
- `backend/app/understand.py` (#12 only: logging and key bookkeeping)
- `scripts/label_categories.py` (#12 only: the provider pool that
  `understand.py` shares with the batch labelling and extraction scripts)

#13 (tests and CI) changes none of these files. It only adds files outside
`backend/` and `scripts/`, and changes the frontend's dev tooling.

#14 and #15 change `backend/app/main.py` again and add:
- `backend/app/unit_guard.py` (#14);
- three read-only check scripts: `scripts/check_unit_guard.py` (#14),
  `scripts/check_match_unchanged.py` (#14 and #15) and
  `scripts/check_split_documents.py` (#15).

#16 changes `backend/app/main.py` and `scripts/check_match_unchanged.py`
again, and adds `backend/app/corrections.py`.

#17 changes `backend/app/main.py` and `backend/app/corrections.py`, and adds
`backend/app/answers.py`.

#18 changes `backend/app/main.py` and `backend/app/corrections.py` again.

#19 changes `backend/app/main.py` again (display only).

#29 changes `backend/app/main.py` again and adds `backend/app/limits.py`.
#30 changes `scripts/restore_data_backup.py` and adds `scripts/data_archive.py`,
`scripts/make_data_archive.py`, `scripts/demo_cache.py`, `scripts/purge_cache.py`,
`scripts/container_entrypoint.py` and `backend/Dockerfile`.

No frozen file changed.

This log was compiled from the code and the work sessions, not from git.
Where the tag sits relative to the first version of `main.py` was not
checked. If the tag already contains that version, section 1 is not a
post-freeze change.

**Evidence types used below.**

- **Corpus scan:** a count over all 2,045 constraint records or their 7,939
  residual conditions.
- **Dev row:** one of the 20 dev-split gold rows.
- **Hand-made query:** a query written to exercise a case; it is not in the
  gold set.

No change was tuned on recall, MRR or extraction metrics. The test split was
scored once, on 2026-10-29, after changes 1–12 (see
[2026-10-29: test split scored once](#2026-10-29-test-split-scored-once)).
Since then:
- **#13:** tests and CI, with no application code changed;
- **#14:** the unit guard, behind `UNIT_GUARD`, off by default;
- **#15:** a display-only fix to the documents list;
- **#16:** the person's corrections. They change a status, or what is
  retrieved, only when the person submits one;
- **#17:** up to three follow-up questions, with one-number replies read in
  code. It can change a status, because more facts reach the matcher.
- **#18:** the income question's "whole family" and "only my own" choices,
  and the next field when an asked one still blocks. It can change a status
  only through answers.
- **#19:** each card's checks, "How we checked this". Display only; it
  cannot change a status.
- **#20:** the row that says why a card needs checking when none of its
  checks does. Display only; it cannot change a status.
- **#21:** an age worked out from a date of birth when understand() left it
  empty. Behind `DOB_AGE`, default off; it can change a status only when on.
- **#22:** narrows #21, so that a document's or an event's date is never
  read as a date of birth, and adds three Hindi and Telugu birth cues.
  Behind `DOB_AGE`, default off; it can change a status only when on.
- **#23:** narrows #21 again: in a description, a birth cue counts only
  right next to its date. It also adds five Hindi and Telugu cues. Behind
  `DOB_AGE`, default off; it can change a status only when on.
- **#24:** which feature flags are on, in a start-up log line and in
  `GET /health`. Observability only; it cannot change a status.

## Summary

| # | Change | Can it change a status? | Main evidence |
|---|---|---|---|
| 1 | HTTP API | No | 3 dev queries; 12 hand-made scheme-name cases |
| 2 | Certainty sort | No (order only) | 1 dev row (gold_053) |
| 3 | Caveats list | No | Hand inspection of dev rows gold_007, gold_053 |
| 4 | Requirement markers | Only through #5 | Corpus scan |
| 5 | Stricter-number downgrade (rules b/c/d) | **Yes: eligible → needs_checking only** | Corpus scan; 1 hand-made query. **Never fired on dev** |
| 6 | Quoting and count rule | No (text only) | 1 dev row (gold_007) |
| 7 | Downgrade reason templates | No (text only) | 1 hand-made query |
| 8 | Restatement rule fix | Only eligible → needs_checking, through #5 | 1 dev row (gold_007); corpus audit |
| 9 | Evaluation runs `collect()`/`finalize()` | No (measurement) | — |
| 10 | `requirements.txt` | No | — |
| 11 | Frontend wiring: CORS from `ALLOWED_ORIGINS`, verbatim flags, dependent-note flag | No | The real UI driven against the running API; corpus scan |
| 12 | Provider failure logging and per-minute key cooldown | No line that decides a status changed. Indirectly, only through which provider answers | Stubbed-provider simulations; 1 real query; output byte-identical on 2 hand-made cached queries |
| 13 | Automated tests and CI | **No:** tests and CI only, with no application code changed | The suite itself; a SHA-256 manifest of `data/index`, `data/interim` and `data/gold`, unchanged; `git diff` shows no change under `backend/` or `scripts/` |
| 14 | Unit guard (`app/unit_guard.py`) | **Only when on.** Drop-only, behind `UNIT_GUARD`, default off. When on, it can move a status to needs_checking, never to eligible or not_eligible | Corpus scan of all 220 cached understandings: 0 drops; a property test over 1,500 generated profiles; `/match` on 98 cached queries, flag off and on, identical apart from #15 |
| 15 | `split_documents` keeps a number that belongs to a document name | **No:** display only | Corpus scan of 2,062 documents lists: 4 change, 0 lose an item; `/match` on 98 cached queries: 5 responses differ, in their documents lists only |
| 24 | Which feature flags are on: one start-up log line (`flags: UNIT_GUARD=off DOB_AGE=on`) and `"flags": {"UNIT_GUARD": false, "DOB_AGE": true}` in `GET /health`; names and on/off only. conftest now clears every flag, not only `UNIT_GUARD` | **No: observability only.** Reads the flags the same way `/match` does; `/match` doesn't call it | 15 tests (the line for each combination, no other variable's value, logged before the warm-up; `/health` true/false, read per request; every module's `FLAG` registered); `/match` on 107 cached queries against baselines saved from `062c7a6` before the change, guard and `DOB_AGE` off and on: all identical |
| 23 | Narrows #21 again: in a description a birth cue counts only right next to its date (at most three linking words such as on, the, of, is, को, का, తేదీ between; a comma, full stop or danda breaks it), so a cue elsewhere in the sentence no longer makes a date count; replies to the age question unchanged. Adds the cues జనన తేదీ, పుట్టిన తేదీ, పుట్టిన రోజు, जन्म तारीख, जन्म दिनांक | **Only when on.** Behind `DOB_AGE`, default off. When on, it mostly removes ages #22 would have read; the added cues read a few more | 24 more tests and a property test over 1,500 generated sentences (a date more than three words from every cue, or behind a comma or full stop, never gives an age from a description); the cache has no date with a cue; `/match` on 101 cached queries against baselines saved from `7ad4402` before the change, guard and `DOB_AGE` off and on: all identical |
| 22 | Narrows #21: "birth" in a document's name (birth certificate, जन्म प्रमाण पत्र, జనన ధృవీకరణ పత్రం) is no cue; a date with an issue, registration, application, receipt, validity or expiry word next to it is skipped; of several dates in a sentence only the one at the cue counts. Adds the cues पैदा हुआ/हुई, जन्मा/जन्मी, జన్మించాను/జన్మించింది | **Only when on.** Behind `DOB_AGE`, default off. When on, it mostly removes ages #21 would have read, but it also reads a few #21 missed (the added cues, the date at a cue among several) | 47 more tests and a property test over 1,500 generated sentences (a date used only with an event word never gives an age); the 222 cached understandings hold 2 dates, neither cued nor next to an event word; `/match` on 101 cached queries against baselines saved from `02f5a28` before the change, guard and `DOB_AGE` off and on: all identical |
| 21 | Date of birth → age (`app/dob.py`): an empty age is worked out from a date of birth with a birth cue in its sentence and no relative named there, or from a date replying to the age question; low confidence when the day/month order changes the age. Shown as "derived" | **Only when on.** Behind `DOB_AGE`, default off. When on, a filled age reaches the matcher: high confidence can turn unknown age checks into passes or fails; low confidence can't fail a condition | 93 tests (every format, leap day, birthdays, ambiguity, cues and relatives, `/match` precedence, flag off unchanged) and a property test; corpus scan of 121 cached v4.1 understandings: 2 with an empty age and a date, neither cued, so nothing filled; `/match` on 101 cached queries against baselines saved from `43ec4b6` before the change, guard off and on, `DOB_AGE` off and on: all identical |
| 20 | The why-row: a needs_checking scheme that no typed condition explains gets one more decisive "Couldn't check" row naming the path that set the status (`no_checkable_rules`, `nothing_about_you`, `registration_gate`, `other_condition`, `stricter_limit`); the invariant that every needs_checking card has a decisive non-pass row and every not_eligible card a fail | **No: display only.** Built after the status is set, from data the pipeline already has, which it only reads; nothing reads it | API tests for each path on fixture schemes; the invariant checked on every `/match` response the tests build; `/match` on 101 cached queries, flag off and on, against baselines saved from `c1a6b4a` before the change: only rows appended to `results[i].checks`, on exactly the 62 results that broke the invariant, and none breaks it now |
| 19 | Each card's checks (`Result.checks`, "How we checked this"): every typed condition the matcher evaluated, with the person's value and the scheme's own rule text | **No: display only.** Built after the status is set, from conditions that are only read; nothing reads it | API tests with the real matcher on fixture schemes (order, values, rule text, with and without checks identical); `/match` on 101 cached queries, flag off and on, against baselines saved from `ee257c2` before the change: only `results[i].checks` added |
| 18 | Whose income, and the next field: the income question offers family and own-income choices whose words the matcher reads; a confirming reply adds its words to the evidence; an asked field that still blocks makes way for the next | **Only through answers:** a reply that states its basis can now decide an income cap, and more questions can be asked (still at most 3) | The choices' words run through the real basis reader in en, hi and te; the real matcher on a family and an individual cap; next-field tests with match stubbed; `/match` on 98 cached queries, flag off and on, against baselines saved before the change: identical |
| 17 | Follow-up questions (`app/answers.py`): up to 3 rounds, never the same field twice; a one-number reply is read as its field | **Yes:** more facts reach the matcher. Parsed replies enter as corrections (high confidence, the reply as evidence), and other replies go back into the description for understand() | Parser tests on every listed format and the refusals; round logic with understand, match and explain stubbed; `/match` on 98 cached queries, flag off and on, against baselines saved before the change: only the new `clarifying_field` key differs |
| 16 | Corrections (`app/corrections.py`): the person edits or removes understood fields | **Only when the person submits a correction;** corrected values enter at high confidence. It can change which schemes are retrieved, only when the person corrects state or occupation | A removal property test over 1,500 profiles; conservativeness tests against the matcher; `/match` on 98 cached queries, flag off and on, against baselines saved before the change: 0 unexpected differences, the 742 allowed ones all the two new keys |

Across every step, nothing moves a status upward, and nothing produces
`not_eligible` that the matcher did not already produce.

## 1. HTTP API (`main.py`)

- **What:**
  - `POST /match` runs understand → hybrid retrieval (top 10) → match →
    explain.
  - It returns `profile_confidence`, `clarifying_question`, `notice` and
    `results`.
  - `GET /health` answers without loading the model. The index and bge-m3
    load once at startup.
  - A clarification is appended to the query and the whole pipeline runs
    again.
  - A clarifying question is asked only when no clarification was given. It
    is understand's fallback question, or the matcher's chosen field worded
    by `phrase_question`.
  - `notice` fires when the person names something ending in Yojana, Scheme,
    Card, Nidhi or Bima that no corpus scheme name matches (fuzzy token
    match).
  - Each result carries `documents` (the scheme's `documents_text` split into
    items), `apply_url` (the myScheme page), `last_updated` and `source_url`.
  - Results outside explain()'s five get generate.py's code template.
  - If no LLM provider answers, the API still returns results with template
    reasons.
  - CORS allows localhost and a Lovable placeholder domain.
- **Why:** the frontend's response shape.
- **Evidence:**
  - Three dev queries (English, Hindi, clarify) through a running server.
  - The notice matcher was checked on 12 hand-made names: the four invented
    gold names and eight real or generic ones.
  - The document splitter was checked on about 10 sampled records.
- **Statuses:** passed through unchanged.

## 2. Certainty sort (`postprocess.sort_key`)

- **What:** results are grouped eligible → needs_checking → not_eligible.
  Within a group:
  - first version: schemes where a condition about the person passed (state
    and board registration don't count), then fewest unverified conditions,
    then most personal passes, then retrieval rank;
  - current version: the personal-pass flag, then retrieval rank. The owner
    removed the two middle keys.
- **Why:** on gold_053, National Family Benefit Scheme (a death benefit) sat
  above the disability pension the row expects.
- **Evidence:** one dev row (gold_053). With the current key, nfbs is again
  above igndps on that row, because retrieval rank decides between them.
- **Statuses:** never; order only. The sort runs after explain() has chosen
  its five, so it doesn't change which schemes are explained.

## 3. Caveats list

- **What:** each result carries `caveats`: every unverified condition of the
  scheme that is requirement-shaped (#4) and not a restatement (#8), verbatim,
  in record order. It is filled for eligible and needs_checking results and
  empty for not_eligible ones.
- **Why:** an eligible result with unchecked conditions read as a clean
  match. gold_053's nfbs showed eligible with no hint that it requires the
  breadwinner to have died.
- **How it evolved:** hand inspection of the five eligible results on gold_007
  and gold_053 (farmer-insurance, rythu-bima, pmjjby, igndps, nfbs) drove it:
  1. a quoted first residual;
  2. a requirement filter;
  3. a filter for residuals restating passed checks;
  4. a number guard;
  5. finally the full list.
- **Statuses:** the list itself never changes a status.

## 4. Requirement markers

- **What:** a residual counts as a requirement if it contains must, should,
  shall, required, only, cannot, excluded, at least, minimum, maximum, not
  more than, not less than, up to, ineligible, not eligible, will not or
  shall not.
  - Bare "eligible" was dropped: it matched grants such as "Dwarfs are also
    eligible for this scheme."
  - An "… is/are also eligible" clause is removed before the test, so a
    sentence that grants eligibility to another group isn't a requirement,
    while one that also says "must" still is.
- **Evidence (corpus scan):**
  - Requirement-shaped residuals went from 3,903 to 4,980 of 7,939 (+1,077).
  - 35 inclusion-only sentences stay excluded.
  - An early version of the inclusion rule wrongly dropped one real
    requirement (safaew-bcew). The rule was changed to the clause removal
    above.
  - 2,959 residuals have no marker and are never caveats. That rule was
    left unchanged.
- **Statuses:** only indirectly. More requirement-shaped residuals means more
  candidates for #5.

## 5. Stricter-number downgrade (rules b, c, d)

- **What:** a residual is a "stricter number" when it is about the same
  quantity as a passed check and states a number that check's constraint
  doesn't contain. The quantities are age, income, land, or disability
  percentage against the 40% PwD benchmark. For an eligible scheme:
  - **(b)** the person gave a confident value that satisfies the bound parsed
    from the residual: it is treated as a restatement. No caveat, no change.
  - **(c)** the value is missing or low-confidence, or the bound can't be
    parsed: the status goes eligible → needs_checking.
  - **(d)** the value is known and violates the bound: eligible →
    needs_checking. It never becomes not_eligible, because regex parses are
    not confident enough to exclude anyone.
- **Why:** the matcher passes the PwD category at a fixed 40%. igndps's own
  text requires more than 80%, so a person with 45% would have been shown
  eligible.
- **Evidence:**
  - A corpus scan found residuals with a number stricter than the typed
    constraint in 101 schemes, about 5% of records. By kind: age 77,
    disability 21, land 12, income 11 residuals. This was a regex-based
    upper bound.
  - The rule was then exercised on **one hand-made query**: "I am 60 years
    old, I work as a farmer in Telangana, …". There, rythu-bima's "18-59
    years" rule moved it from eligible to needs_checking.
- **Known gap:** **the rule never fired on dev.** Status transitions over all
  200 dev results were X → X in every run, so dev gives no evidence for or
  against it. The dev row with a stricter residual (gold_053, igndps, "more
  than 80%") falls under rule (b), because the person stated 82%.
- **Known weaknesses (described, not changed):**
  - Of the 140 stricter-number candidates in a corpus simulation, 68 have
    bounds the parser can't read. Those always take rule (c) when the scheme
    is eligible. An example is "The age of the male applicant should be 60
    years or above."
  - A number next to category words is read as a disability percentage even
    without disability wording. 6 cases, such as marks percentages or
    student counts.
  - Note numbering and years count as numbers.
- **Statuses:** **yes**, eligible → needs_checking only.

## 6. Quoting and count rule

- **What:**
  - No caveat is quoted in the reason. A result with caveats gets a count
    appended: "N condition(s) of this scheme still to confirm." This applies
    to eligible and needs_checking results, in English, Hindi and Telugu.
  - The only quoted condition is the one that caused a #5 downgrade (see #7).
  - A quoted condition must be an exact substring of the scheme's residual
    conditions or `eligibility_text`, or it is dropped (the grounding check).
  - Before this, the first caveat was quoted, followed by "And N more
    condition(s) to check."
- **Why:** quoting the first caveat surfaced whichever condition came first
  in the record, not the most important. On gold_007, rythu-bima's reason
  quoted "The applicant can apply for a single policy only."
- **Evidence:** one dev row (gold_007) and the owner's decision.
- **Statuses:** never.

## 7. Downgrade reason templates

- **What:** a result moved to needs_checking by #5 gets a reason written in
  code, not generate.py's template:
  - With a known value: "You said your age is 60; this scheme's own text
    says: <residual>."
  - With an unknown value: "This scheme requires: <residual> That couldn't
    be checked from what you told us."
  - Then the checks that genuinely passed, excluding the field that caused
    the downgrade, and a count of the other caveats.
  - The quoted residual has leading punctuation, colons and quote marks
    stripped, is grounding-checked, and is never truncated.
  - Hindi and Telugu templates exist; the residual stays verbatim in English.
- **Why:** on the hand-made age-60 query, generate.py's template said "age
  (60) … checked out" for a scheme downgraded on age. It also carried a
  stray “: from the chunk text.
- **Evidence:** one hand-made query.
- **Statuses:** never; text only.

## 8. Restatement rule fix

- **What:** a residual is treated as already checked only if:
  - **(a)** it is, word for word, the clause a passed check was read from
    (compared after lowercasing and collapsing punctuation and whitespace;
    multi-clause spans are split on " | "); or
  - **(b)** rule (b) of #5 settles it.
  Three rules were removed:
  - a residual counted as checked when it merely mentioned an occupation
    word of a passed check;
  - one that mentioned a subject word (state, age, category, land, income,
    BPL, marital status, residence) whose numbers the check covered;
  - span containment in either direction.
- **Why:** on gold_007, rythu-bima's "The farmer should have a bank account
  in their name…" and "The farmer should pay the required premium…" were
  hidden, because they contain "farmer" and the occupation check passed.
- **Evidence:** one dev row (gold_007), then a corpus audit simulating every
  typed field as passed.
  - Before, suppressed as restatements: 1,397. That is 791 exact span, 143
    span containment only, 136 occupation word, 320 subject word without
    numbers, and 7 subject word with equal numbers.
  - After: 816.
  - Caveats shown in the simulation went from 3,362 to 4,024.
  - On dev, eligible results with no caveats went from 4 to 2.
- **Cost:** some genuine near-duplicates are now shown as caveats, because
  they aren't the exact source clause:
  - "The applicant should be a resident of India." on igndps;
  - "The applicant must be residing in India." on pomis;
  - "The farmers must be from Telangana state." on rythu-bima for a Telangana
    farmer.
- **Statuses:** only eligible → needs_checking, through #5. There were 12
  more age/income/land/disability candidates in the simulation, which
  containment matches used to shadow. None changed on dev or on the five
  verification queries.

## 9. Evaluation uses the API's post-processing

- **What:** `postprocess.collect()` builds `finalize()`'s input: explain()'s
  text, or generate.py's template outside the five it covers.
  - Both `main.py` and `scripts/evaluate_generate.py` call `collect()` then
    `finalize()`, so evaluation scores exactly what `/match` returns: final
    statuses, reasons, caveats and order.
  - The script gained `--limit` and `--out` for smoke tests.
- **Evidence:** a 2-row smoke test. It executed; no metrics were read.
- **Statuses:** never; measurement only.

## 10. `backend/requirements.txt`

- **What:** pinned runtime dependencies, matching the installed versions
  (verified).
- **Why:** deployment.
- **Statuses:** never.

## 11. Frontend wiring (`main.py`)

- **What** (commit `13488d89`, 2026-09-23, tag `frontend-wired`):
  - **CORS:** the allowed origins come from `ALLOWED_ORIGINS`, set in the
    environment or in the repo-root `.env`. `main.py` loads that file by a
    path relative to its own location, not the working directory.
    - Format: comma-separated exact origins; trailing slashes are removed.
    - The default is `http://localhost:8080`, the frontend's dev server.
    - An origin containing `*` stops startup with an error.
    - Methods: POST and OPTIONS. Header: `Content-Type` only. No
      credentials.

    This replaces #1's setting of localhost plus a Lovable placeholder
    domain.
  - **`caveats_verbatim` and `unverified_verbatim`:** one boolean per entry
    of `caveats` and of `unverified_conditions`. Each says whether that entry
    appears word for word in the scheme's `eligibility_text`, using the same
    check as #6's grounding (`postprocess.is_grounded`).
  - **`requires_dependent_note`:** when a scheme requires a dependent, the
    matcher adds a fixed sentence to `unverified_conditions`: "the scheme
    requires a dependent (see the scheme text)". It isn't scheme text, so the
    API takes it out of `unverified_conditions` and reports this boolean
    instead. The frontend shows its own fixed line. `main.py` keeps a copy of
    the sentence and asserts at startup that `matcher.py` still contains it.
- **Why:**
  - The browser calls the API directly, so CORS has to name the frontend's
    origin.
  - Extraction asks for verbatim residuals but doesn't enforce it. The UI
    shouldn't present a paraphrase, or the matcher's own sentence, as the
    scheme's words.
- **Evidence:**
  - **UI runs:** the real UI, driven with Playwright against the running
    API, in five scenarios: English, Hindi, the clarify flow, an invented
    scheme name, and the server-down error screen.
  - **Preflight checks (2026-09-23):**
    - The CORS preflight was checked in the browser and with curl. An origin
      of exactly `http://localhost:8080` is allowed.
    - `http://127.0.0.1:8080`, `http://localhost:8081` and the LAN address
      get `400 Disallowed CORS origin`.
    - A non-allowed request header gets `400 Disallowed CORS headers`.
  - **Corpus scan (2026-10-02):** 118 of the 7,939 residuals (1.5%), in 64
    schemes, are not word for word in their scheme's `eligibility_text`.
    Those are the entries the flags mark `false`.
- **Statuses:** never. The fields sit alongside the existing ones, and CORS
  only decides which browser origins may call the API.

## 12. Provider failure logging and per-minute key cooldown

- **What** (commit `bb0e4c4a`, 2026-09-24). This is logging and key
  bookkeeping only. It touches three files: `scripts/label_categories.py`
  (the provider pool that `understand.py` and the batch scripts share),
  `backend/app/understand.py` (frozen) and `main.py`.
  - **Logging:**
    - Every failed provider attempt logs one line: provider, key name, error
      kind (`retryable`, `fatal`, `rate_minute` or `daily_quota`), HTTP
      status, attempt number and a truncated message.
    - Every answer logs the provider, the key and the time taken.
    - The existing messages are kept word for word.
    - The server writes these lines in uvicorn's format. The batch scripts
      still print them above their progress bar: failures and retries, but
      not answers.
  - **Swallowed errors:** `main.py` now logs the `understand()` and
    `phrase_question()` errors it swallows. The swallowing itself is
    unchanged.
  - **In `understand.py`:**
    - `_pools()` passes `minute_cooldown` to both pools. Provider order is
      unchanged: Gemini, then Groq.
    - A line is logged when a provider is skipped because no key is usable,
      and when a fatal error disables it.
    - A new read-only `provider_status()`.
  - **Per-minute key cooldown (API only):**
    - Three consecutive per-minute 429s on a key, within one call, bench
      that key for 60 s. Before, they retired it until restart.
    - A daily cap still retires a key for the life of the process.
    - The batch scripts keep permanent retirement, so a long run paces itself
      as before.
  - **`/health`:** for each provider, the number of keys in total,
    available, cooling down and retired; the seconds left on each cooldown;
    and the last failure (time, key, kind, HTTP status). No provider is
    called.
- **Why:**
  - **Silent failures.** A server log showed Groq 429s and no Gemini lines.
    Gemini's 5xx, timeout, connection and fatal errors fell through to Groq
    without any message, and successes were never logged.
  - **The cache showed what happened:** Groq answered every call from 14:59
    UTC on 2026-09-23. One Gemini answer at 15:03 proved Gemini was failing
    silently, not retired.
  - **Permanent retirement.** Three per-minute 429s retired a key until
    uvicorn restarted, though such limits clear within a minute.
  - **Why 60 s:** both providers define their per-minute limits over a 60 s
    window. In the log of the 1,904-scheme extraction run, 86 of 87
    per-minute 429s cleared after one 20 s wait, and the other after
    20 s + 40 s.
- **Evidence:**
  - **Stubbed providers:** fake keys, no API call.
    - A Gemini 503 on every attempt now logs three Gemini failure lines
      before Groq answers.
    - Three per-minute 429s put a key in a 60 s cooldown and the next key
      answers. After 61 s of real time, the first key is used again.
    - The batch-script path still retires the key, with the old messages.
  - **One real, uncached query:** three `[gemini] GEMINI_API_KEY answered`
    lines.
  - **Output unchanged:** two hand-made queries, both cached and not gold
    rows: an English Andhra Pradesh farmer and a Hindi Uttar Pradesh widow.
    Their full `/match` responses were **byte-identical** before and after
    the change. The server's caches pointed at scratch copies, so
    `data/cache` was not written.
- **Statuses:**
  - **No line touched decides a status or affects output:** no prompt, model
    name, temperature, parsing or validation line.
  - **Indirect effect:** which provider answers an uncached call can differ
    after a burst of per-minute 429s. A cooled-down Gemini key now returns
    after 60 s, where before Groq answered until restart.
- **Known weaknesses (described, not changed):**
  - A single fatal error still disables a provider until restart, for
    example one 400 from Gemini on an unusual prompt. It is now logged at
    ERROR.
  - `/health` is public and shows key variable names, though never the
    values.

## 2026-10-29: test split scored once

This entry is not a change. It records when the test split was scored,
against which code, and where the scored run's understand outputs came from.

- **What was scored:** the test split, once, on 2026-10-29, at commit
  `6b1ac224`. No file under `backend/` or `scripts/` has changed since
  2026-09-24, so the code is that of `bb0e4c4a`, including #12. The split
  has 82 rows; the 2 `skip_scoring` rows are excluded.
  - **Retrieval, all three modes (BM25, dense, hybrid), for raw and for
    rewritten queries:** `data/eval/test_20261029-191521.json` (raw) and
    `data/eval/test_20261029-192759.json` (rewritten, with profile
    extraction).
  - **End to end:** `data/eval/e2e_test_20261029-193348.json`.
  - **Generation:** `data/eval/generate_test_20261029-200355.json`.
  - **Results:** `docs/TEST_RESULTS.md`.
- **Where the understand outputs came from (the owner's account):**
  - the 82 understand outputs were produced about 18 hours before the scored
    run, by a first attempt that was interrupted;
  - that attempt was killed before it wrote any result file, and before any
    metric was computed or read;
  - the scored run read the outputs from the cache.
- **What the disk shows is consistent with that account:**
  - the cache entries were created on 2026-10-29 between 00:49:11 and
    00:58:28 IST, and the scored files between 19:15 and 20:03 IST;
  - both scored runs that call understand report 82 of 82 rows cached;
  - `data/eval/` holds no earlier test result file;
  - the scored generation run found none of its calls cached, so the first
    attempt left no generation output;
  - no code changed between the two;
  - the cache also holds gold_001 twice, 15 s apart.
- **Resuming from cache after an interrupted run is not a second scoring.**
  - Nothing was scored or read in the first attempt, and no code changed
    before the scored run, so no test result could have shaped the system.
  - The cache only spared the scored run from repeating the understand
    calls.
- **Statuses:** none; this is measurement only.
- **Afterwards:**
  - #13 added tests and CI;
  - #14 added the unit guard, off by default;
  - #15 is a display-only documents fix;
  - #16 adds the person's corrections;
  - #17 adds up to three follow-up questions;
  - #18 adds the income choices and the next field;
  - #19 adds each card's checks, display only.

  None of them touches a frozen component.
  - The deployed retrieval mode is still hybrid, although dense scored higher
    on every positive retrieval metric (`docs/TEST_RESULTS.md`).
  - Any later change can be measured on dev only. Re-scoring test would make
    it a second dev set.

## 13. Automated tests and CI

- **What** (2026-11-28; uncommitted at the time of writing):
  - **A pytest suite** in `tests/backend/`, with `pytest.ini`
    (`pythonpath = backend`) and `requirements-dev.txt` (pytest 8.4.2). It has
    230 tests plus 8 strict `xfail`s and runs in about 4 s.
  - **Guards in `tests/conftest.py`.** Every stub is a monkeypatch that pytest
    undoes after each test, so no file under `backend/app/` changed. A test
    fails if it:
    - opens a file under `data/` or a `.env` file;
    - reaches the provider path (`understand._generate` and `_pools`, or the
      pool's clients and calls);
    - loads bge-m3 or the index;
    - opens a socket.

    It fails even when the code under test catches the error.
  - **Stand-ins:**
    - a fake encoder behind `matcher.embed_many`, with settable similarities;
    - a fake provider that replaces `understand._generate`;
    - the caches redirected to a temporary folder.
  - **Synthetic fixtures** in `tests/fixtures/`: six schemes, their
    constraint records (one an extraction-failed stand-in) and their chunks.
    The records pass `extract_constraints.validate_constraints` and
    `validate_provenance`. The chunks are generated by
    `build_chunks.build()` (`tests/fixtures/make_chunks.py`), and a test
    checks they stay in sync.
  - **Frontend:**
    - vitest 5.1.2 as a dev dependency, with `vitest.config.ts`;
    - tests for `toMatchResponse()` in `src/lib/api.test.ts`;
    - npm scripts `test` and `typecheck`;
    - the Node version pinned in `frontend/.nvmrc` (26.0.0).
  - **CI:** `.github/workflows/ci.yml`, on push to `main` and on pull
    requests. Two jobs:
    - pytest on Python 3.13, with the CPU build of torch;
    - `npm ci`, the typecheck, the tests and a production build.

    No secrets are used.
- **Why:** before this, the only checks were evaluation runs, which spend LLM
  quota. The tests protect the frozen behaviour during deployment work
  (`PROJECT_STATUS.md` §5, M5).
- **Evidence:**
  - **Frozen data:** a SHA-256 manifest of every file under `data/index`,
    `data/interim` and `data/gold` (6,277 files, macOS metadata excluded) was
    identical before and after.
  - **Code:** `git diff` shows no change under `backend/` or `scripts/`.
  - **A clean copy:** the files git would commit were copied into a folder
    with no `data/interim`, `data/index`, `data/cache` or `.env`. pytest passed
    there, and so did `npm ci`, the typecheck, the tests and the build.
  - **The CI workflow itself has not yet run on GitHub.**
- **What the tests found.** Each finding is pinned as a strict `xfail` with
  its reason, and none was fixed here.
  - `understand.validate` accepts the unconverted number when the evidence
    states a unit. "8,000 a month" can stand as an annual income of 8,000,
    "2 lakh" as ₹2, and "2 hectares" as 2 acres. `_derivable` always allows
    the ratio 1. An understated income or landholding can then pass a cap.
  - `postprocess.stricter_bound` misses two common forms, so an eligible
    scheme with such a residual takes rule (c), a downgrade, instead of rule
    (b):
    - Indian digit grouping: "less than ₹1,20,000" is read as 120, then
      dropped as implausible;
    - "must not exceed" ("not exceeding" is recognised).

    This adds to #5's known weaknesses, and "60 years or above" is pinned too.
  - `main.split_documents` drops a number that belongs to an item. In
    `data/interim` that makes "Passing certificate of class 12" read
    "Passing certificate of class" (ngy), "Form 14" read "Form" (famcofg) and
    "Annexure 1" read "Annexure" (dsctassgcsccm). `main.py` isn't frozen, but
    this change was tests only.
- **Statuses:** **cannot change a status.** No application code changed.

## 14. Unit guard (`backend/app/unit_guard.py`, behind `UNIT_GUARD`)

- **What** (2026-11-28; uncommitted at the time of writing): a new module
  that `main.py` applies right after `understand()`, on a copy of its result,
  and only when the environment variable `UNIT_GUARD` is exactly `"1"`. It
  drops a numeric field when the field's own evidence shows a unit the value
  ignored. The value becomes null, and its confidence and evidence are
  removed. The rules:
  - **income, monthly:** a monthly marker (month, monthly, per month, p.m.,
    महीना/महीने, माह, मासिक, నెల), and the value equals a stated figure but
    not 12 times one;
  - **income, lakh or crore:** lakh or crore (लाख, करोड़, లక్ష, కోటి), and a
    value below 1,000;
  - **land:** hectares (हेक्टेयर, హెక్టార్), and the value equals the number
    written before that word, not 2.471 times it.

  It reuses `understand.py`'s own unit patterns and number reader, read-only.
  It never converts a number. Each drop is logged with the field and the
  reason, never the person's text or the value. `.env.example` documents the
  flag.
- **Why:** frozen `understand.validate` always allows a value to skip the
  conversion its evidence states (#13, `_derivable` allows the ratio 1). An
  understated income or landholding can then pass a cap. The guard closes
  that without touching `understand.py`. Dropping rather than converting
  keeps code from guessing: the field becomes unknown, and can become the
  clarifying question.
- **Evidence:**
  - **Corpus scan** (`scripts/check_unit_guard.py`, read-only): all 220
    cached understand() results, across every prompt version, give **0
    drops**.
    - Under understand-v4.1, 26 cached incomes and 20 landholdings were
      checked. 20 gold-row incomes carry a monthly or lakh marker, and the
      model converted every one correctly (for example gold_014, "12,000
      rupees a month" stored as 144,000).
    - No cached evidence is in hectares.
    - So the guard has not yet caught a real error: it guards against an
      error the frozen validator allows but the cached outputs don't show.
  - **Tests** (`tests/backend/test_unit_guard.py`):
    - each rule in English, Hindi and Telugu, and correct conversions kept;
    - the input is never changed;
    - the log carries no text or value;
    - `enabled()` is true only for `"1"`;
    - a property test over 1,500 generated profiles and six schemes. The
      guarded profile only ever has nulls where the original had values. Per
      scheme, a status stays or becomes needs_checking, through the matcher
      and through `finalize()`. Per condition, a result stays or becomes
      unknown. Both eligible → needs_checking and not_eligible →
      needs_checking occur.
    - The three `understand` xfails from #13 now run twice. With the guard
      on they pass, and with it off they are still strict xfails.
  - **`/match` unchanged** (`scripts/check_match_unchanged.py`, new). A
    baseline was saved from `main.py` before #14 and #15, with the flag off,
    on the 98 cached queries that need no LLM call. 20 others were refused.
    After both changes:
    - with the flag **off:** 93 responses identical, 5 differing only in
      their documents lists (#15), and no other difference;
    - with the flag **on:** the same, because no cached query triggers a
      drop.
- **Statuses:** **can change a status only when on.**
  - **Drop-only, behind `UNIT_GUARD`, default off.**
  - **Off:** `main.py` never calls it, and output is unchanged (tested, and
    checked on the 98 cached queries).
  - **On:** a scheme can move eligible → needs_checking or not_eligible →
    needs_checking. It can never become eligible or not_eligible because of
    the guard.
- **Not done:**
  - The evaluation scripts don't apply the guard, so it has no dev
    measurement. Measuring it on dev needs the scripts to take the flag, and
    an evaluation run (with the owner's go-ahead).
  - The test split must not be re-scored.

## 15. `split_documents` keeps a number that belongs to a document name

- **What** (2026-11-28; uncommitted at the time of writing): in `main.py`,
  the item-numbering split (`_DOC_NUMBER`) now goes through
  `_split_list_numbers()`.
  - **The rule:** a number after a word that names a numbered thing stays
    with that item, when a space separates the two. The words are class,
    standard, std, form, annexure, annex, appendix, schedule, section, rule,
    article, chapter, clause, para, paragraph, grade, semester and no.
  - **Two exceptions,** where the number is still list numbering:
    - it continues the list's own numbering, as in "1. Aadhaar 2. Mobile No
      3. Photo";
    - it is glued to the word, as in "Claim Form1. Death Certificate2.".
  - **Where items split:** exactly where they did before; only the number
    moves back onto its item. A ")" stays when it closes a "(" in the item.
- **Why:** the documents list dropped the number from "Passing certificate
  of class 12", "Form 14" and "Annexure 1" (#13 found it).
- **Evidence:**
  - **Corpus scan** (`scripts/check_split_documents.py`, read-only, old =
    `bb0e4c4`): of 2,062 documents lists, **4 change** and **0 lose an item**.
    All 4 are the fix:
    - dsctassgcsccm ("Annexure 1");
    - famcofg and fasuofug ("Form 14");
    - ngy ("class 12").
  - **A first version kept the number by not splitting at all.** That would
    have merged "Marks card of std 10) Aadhaar card" into one item. On the
    corpus it gave the same 4 changes, because no real list has that shape.
    A test case showed the merge, and the version above replaced it. The
    corpus scan was then run again, with the same result.
  - **`/match` on 98 cached queries:** 5 responses differ, in their documents
    lists only (gold_004, gold_061, gold_064, gold_072, gold_076). Each gains
    the missing number.
  - **Tests:** the two `split_documents` xfails from #13 now pass, and new
    cases cover "Section 8", "No. 5", "(std 10)" and numbered lists that
    must still split.
- **Known gap:** two lists still lose a number to the old numbering split,
  in forms the rule doesn't cover. Neither is a regression:
  - pmss, "Category 1 to 5.Copy Of", loses the 5;
  - ysrpk, "factor 8 or 9) Bilateral", loses the "9)".
- **Statuses:** **cannot change a status.** Display only: `documents` is
  built after `finalize()` and feeds nothing else.

## 16. Corrections: the person edits what was understood

- **What** (2026-11-28; uncommitted at the time of writing):
  - **The request:** `POST /match` takes an optional `corrections` object,
    `{field: value}`.
    - **Fields:** only the 15 in `corrections.EDITABLE`, each with its type
      and range: occupation, state, age, gender, income, land, caste
      category, school class, level of study, residence, marital status,
      disability %, minority, BPL and board registration.
    - **Not editable:** `other_facts`, `family`, `applying_for` and
      `prior_benefit_schemes`.
    - **Removal:** `null` removes a field ("not given").
    - **Invalid entries:** a 422, through a validator on `MatchRequest`.
  - **The overlay** (`backend/app/corrections.py`): `main.py` applies the
    corrections after `understand()` and after the unit guard, so a
    correction can restore a field the guard dropped. It works on a copy, and
    the cached understand() result is never changed.
    - **A set value** enters at confidence "high", with the evidence marker
      `[corrected]`. The marker names no basis, so the matcher reads a
      corrected income as basis unknown and corrected land as ownership
      unknown. A correction is therefore never more decisive than the same
      number typed without "our family" or "I own": over a cap or a limit it
      is unknown, never a fail.
    - **The same value as extracted,** compared normalised (state case,
      150000 vs 150000.0, an occupation's case and spacing), is a
      confirmation. It keeps the extracted evidence, and only its confidence
      rises to "high".
    - **A removal** sets the value to null and drops its confidence and
      evidence.
    - **The one refused removal:** the level of study while a school class
      is still given gets a 422. The matcher reads the stage from the class
      when no stage is stated, so that removal could turn an unknown stage
      check into a pass.
  - **Retrieval:** when the person changes or removes their state or
    occupation, `main.py` appends a short English line to the retrieval query
    only, naming the corrected profile's state and occupation, for example
    "State: Telangana. Occupation: farmer.". With no such correction the
    query is byte-identical. A removed field is simply left out of the line.
  - **The response:**
    - `ProfileField` gains `evidence` and `source`, both additive:
      - `evidence` is the span or spans the field came from, when they occur
        in what the person wrote. It is null for a corrected field, and for a
        span taken from the English translation of non-English input.
      - `source` is "extracted" or "corrected".
    - A removed field is listed with a null value.
  - **The frontend:**
    - "What we understood about you" (`src/components/understood-panel.tsx`)
      replaces the profile summary.
    - **Each field:** its label and value, and either "From your words:
      '…'", "You told us" or "You removed this". Each mark has an icon and
      text.
    - **Controls:** Edit, Remove, Undo, and "Add a detail". Every control is
      at least 44 px, with an aria-label.
    - **Sending:** edits collect locally, and one "Update results" button
      sends them all with the original query and language. It is disabled
      while a request runs.
    - **Storage:** corrections are kept in React state only.
    - **Allowlist:** `src/lib/profile-fields.ts` copies it, and a pytest
      checks the copy against the backend's.
  - **Tooling:** `scripts/check_match_unchanged.py` gains `--allow` and
    `--allow-file`. They take exact JSON paths and refuse wildcards. Every
    allowed difference seen is listed, and the exit status is 0 only when
    nothing else differs. This replaces the documents-only class added for
    #15.
- **Why there is no environment flag** (CLAUDE.md rule 2). Rule 2 puts
  anything that can change a status behind a flag that is off by default.
  Here the request's own `corrections` field is that switch, agreed with the
  owner on 2026-11-28:
  - Nothing changes unless the person submits a correction. A request
    without one, or with an empty one, runs exactly the old path; checked
    below.
  - A server flag would make the panel's Edit control silently do nothing,
    unless every deployment remembered to set it.
- **Evidence:**
  - **Unchanged without corrections:** `/match` was run on the 98 cached
    queries that need no LLM call, against two baselines saved from the
    committed code (`253f9f3`) before any change, one with `UNIT_GUARD` off
    and one with it on. The only allowed paths were
    `profile_confidence[i].evidence` and `.source` (i = 0–17).
    - **Both runs:** 0 unexpected differences. The 742 allowed differences
      were all additions of those two keys, 371 each. 1 response was
      identical, having no profile fields.
    - **The method:** the scratch-copy method of #12 was not used. This
      script reads copies of the caches itself and refuses any LLM call.
    - **What it can't cover:** a corrected query needs a fresh explain call,
      which the script refuses. The corrected path is covered by the
      stubbed tests below.
  - **Tests:**
    - `tests/backend/test_corrections.py`:
      - validation of every field and type;
      - the overlay never changes its input;
      - high confidence, the `[corrected]` marker, and confirmations keeping
        their evidence;
      - normalised "same as extracted";
      - matcher scenarios: a corrected income over a family cap is unknown
        where "our family income is …" fails, and corrected land over a limit
        is unknown where "I own …" fails;
      - the guard-then-correct order, and the retrieval line;
      - the frontend allowlist copy;
      - a property test over 1,500 generated profiles and seven schemes.
        Removals only ever leave a status alone or make it needs_checking,
        through the matcher and through `finalize()`, and a condition only
        ever becomes unknown. The refused stage removal is the only case that
        could add decisiveness.
    - **API tests** (`tests/backend/test_main.py`, with understand and
      explain stubbed):
      - corrections reach `match()`, at high confidence with the marker;
      - the line reaches retrieval only for a changed state or occupation;
      - removed fields are listed and unknown to the matcher;
      - `corrections` absent, null and `{}` all give an identical response;
      - translation spans are not shown as the person's words;
      - invalid corrections and the refused removal are a 422, through
        FastAPI's test client.
    - **vitest:** the adapter's new fields; the request body; the panel in
      jsdom (edits collect locally, one request carries them all, the
      button is disabled while a request runs, bad values are caught, every
      control has an accessible name and the 44 px classes); and the edit →
      request flow.
    - **A real problem the panel test caught:** the browser's own min/max
      check on the number input blocked the submit and showed its own
      tooltip in place of the panel's message. The editor form now uses
      `noValidate`.
- **Statuses:** **can change a status only when the person submits a
  correction; corrected values enter at high confidence.** Corrections **can
  change which schemes are retrieved, only when the person corrects state or
  occupation.** A removal can only make a status less decisive.
- **Cost:** a submitted correction that changes a value changes the
  explanation prompt. So each "Update results" spends 1–2 LLM calls for
  `explain()`, and possibly 1 for a clarifying question. `understand()`
  stays cached, because the text doesn't change.
- **Known gaps:**
  - The model isn't told a value was corrected, so a reason may say "you
    said 45".
  - The panel's labels are English only, like the rest of the UI.
  - `bun.lock` was not updated for the new dev dependencies
    (`@testing-library/react`, `@testing-library/dom` and `jsdom`).
    **Resolved 2026-12-02:** `bun install` brought `bun.lock` up to date,
    vitest included. It passes `bun install --frozen-lockfile`, and no
    existing package changed version.

## 17. Up to three follow-up questions

- **What** (2026-12-02; uncommitted at the time of writing):
  - **Rounds:** the single clarifying round is replaced by up to 3
    follow-up questions per search. No field is asked twice.
    - **On the first round:** understand()'s own open question (no field)
      can be asked.
    - **Otherwise:** the field `select_clarifying_field()` picks, unless it
      was already asked; then there is no question.
    - **The response** gains `clarifying_field`, the field asked about (null
      for the open question or none).
  - **Requests:** `MatchRequest.answers` is a list of `{field, text}`.
    - **Limits:** at most 3, counting a `clarification`. More, an unknown
      field or a blank text gives a 422.
    - **`clarification`** still works, as one answer with no field, and is
      appended to the description as before.
  - **Replies** (`backend/app/answers.py`):
    - **Read in code:** a reply for `age`, `annual_income_inr`,
      `land_acres` or `disability_percent` that holds exactly one number.
      The forms are "52", "52 years", "1.5 lakh", "80,000", "2 acres", "1
      hectare", Devanagari and Telugu digits, लाख and లక్ష.
    - **Becomes a correction:** the reply goes through the same
      `corrections.apply()` as #16, with the reply text as its evidence.
      There is no second overlay. It gets the same confirmation rule and the
      same refusal (removing the study level while a class is given is a
      422). An explicit correction for the same field wins.
      `corrections.apply()` gained an optional `evidence_for` for this.
    - **Not read** (left to understand()):
      - two numbers, or none;
      - a value out of range, or a fraction for a whole-number field;
      - a unit that doesn't fit the field (lakh for age, acres for a
        disability, a percentage for income);
      - a monthly, weekly or daily income;
      - a regional land unit (bigha, guntha);
      - every non-numeric field.

      These replies are appended to the description, as the clarification
      always was.
  - **The frontend:**
    - `MAX_CLARIFY_ROUNDS = 3`, in `src/lib/follow-up.ts`.
    - Every reply goes with every request, each with its field.
    - The panel (`src/components/clarify-panel.tsx`) shows "Question N of
      3".
    - "Skip" stops the questions for the rest of the search. Before, it hid
      one question.
    - The page never shows a question for a field already asked, whatever
      the response says.
    - Every follow-up still uses the original search's language.
- **Why:** the frontend allowed 2 rounds but the backend asked once
  (PROJECT_STATUS.md §3.2, M3). And a bare "52" or "1.5 lakh" carried no
  sentence for understand() to read, so the person's answer was often lost.
- **Evidence:**
  - **Unchanged without answers:** `/match` was run on the 98 cached queries
    that need no LLM call, against two baselines saved from the committed
    code (`f248e1b`) before any change, one with `UNIT_GUARD` off and one
    with it on. The only allowed path was `clarifying_field`. The results
    are in the next bullet.
  - **Result (2026-12-02, `scripts/check_match_unchanged.py --allow
    clarifying_field`):** baselines saved 2026-11-28 at `f248e1b` with no
    uncommitted backend or scripts changes.
    - `UNIT_GUARD` off: 118 cached queries; 98 answered from cache and 20
      refused (they would need an LLM call). Of the 98 compared, 0 were
      identical, 98 had only allowed differences and 0 had unexpected
      differences.
    - `UNIT_GUARD` on: the same counts (98 compared, 0 unexpected).
    - Every allowed difference in both runs is `added clarifying_field`
      (98 times each). No other path changed: results, statuses, reasons,
      `profile_confidence`, `clarifying_question` and `notice` are
      identical.
  - **Tests:**
    - `tests/backend/test_answers.py`, 60 tests:
      - every listed format;
      - the refusals: two numbers, none, out of range, a fraction for age,
        cross-field units, monthly and daily income, regional land units;
      - only the four fields;
      - order and evidence in `split()`;
      - a parsed reply's evidence weighs what the same words weigh in the
        description: "1.5 lakh" names no basis, while "our family earns 1.5
        lakh" names family and "we own 2 acres" names owned;
      - the confirmation and refusal rules.
    - `tests/backend/test_followups.py`, 16 tests, with understand, match,
      explain and phrase_question stubbed:
      - the open question on round 1 only;
      - no field twice, and 3 rounds at most;
      - a 4th answer, or 3 plus a clarification, is a 422;
      - malformed answers are a 422;
      - a refine pick is phrased as a refinement;
      - no answers and `[]` give the same request;
      - parsed replies reach the matcher at high confidence with the reply
        as evidence, and aren't appended to the text;
      - other replies are appended in order;
      - an explicit correction wins;
      - a parsed reply is listed as "corrected";
      - the refusal rules hold with answers.
    - **vitest:** the round counter, no field twice, the open question only
      first, Skip, and `clarifying_field` in the adapter. "Question N of 3"
      and Skip are also tested in jsdom.
- **Statuses:** **can change a status: more facts reach the matcher.**
  - **Parsed replies** enter as corrections, at confidence "high", with the
    reply as evidence. A bare number names no income basis or ownership, so
    it is no more decisive than the same number typed in the description.
  - **Other replies** are read by understand(), as a clarification always
    was.
  - **No answers:** the question logic is the old one, and only
    `clarifying_field` is added.
- **Consequences to know:**
  - **A bare income reply can't settle a family-income cap.** (#18 adds
    choices that put "family income" or "my income" into the reply, so a
    reply that states its basis does settle it. A bare amount still
    doesn't.) The question
    asks for the family's income, but the evidence is only what the person
    typed. So "1.5 lakh" has no basis, and under a family cap it stays
    unknown; it can't pass or fail it. Income can't then be asked again. To
    let it count, the question's wording would have to become part of the
    evidence, which would make a reply more decisive than the same words in
    the description. That wasn't done.
  - **When the matcher's pick was already asked, there is no question,** even
    if another field still blocks. This follows the spec literally. Taking
    the next-best unasked field would ask more questions. (Changed by #18:
    the next field that still blocks is asked.)
  - **A client that still sends `clarification`** sends no field, so it can
    be asked the same field again. The frontend sends `answers`.
  - **Cost:** a reply that is appended changes the text, so understand()
    runs again (1–2 LLM calls). A changed profile changes the explanation
    prompt (1–2 calls), and a new question is one small call, often cached.
    A parsed reply skips the understand() call.
- **Measuring it.** No evaluation was run. No existing command measures
  rounds 2–3:
  - **`python scripts/evaluate_e2e.py --split dev`** measures round 1 only:
    the field picked for each clarify row, next to the gold notes. This
    change leaves round 1 as it was, so the command would show nothing new.
  - **Its cost** would be 0 LLM calls. All 20 dev rows have a cached
    understand-v4.1 result, and the two dev clarify rows that pick a field
    (gold_082, state; gold_099, occupation, refine) have their question
    phrasing cached. gold_086 picks none. This was checked from the cache
    and `e2e_dev_20260922-191512.json`, without running anything.
  - **What rounds 2–3 need:** scripted replies for the clarify rows. The
    gold set has none, since a clarify row is one whose answer is missing,
    and it is frozen, so they would be new dev-only data. The cost for the 3
    dev clarify rows would be about 6–30 LLM calls, depending on how many
    replies parse.

## 18. Whose income, and the next field

- **What changed:**
  - **Income choices (frontend):** when `clarifying_field` is
    `annual_income_inr`, the clarify panel shows two choices above the
    answer box, in the original search's language: "Whole family's yearly
    income" and "Only my own yearly income".
    - A choice puts its words in front of what is in the box: "1.5 lakh"
      becomes "family income 1.5 lakh". The other choice replaces them.
    - The person sees the text and can change it. The box is sent as it
      stands, so the evidence is exactly the text they sent.
    - The words alone can't be sent.
    - Labels and words are in `frontend/src/lib/income-basis.json`, which
      the page imports and the tests read.
  - **The words** are forms that `matcher.py`'s basis reader reads. It runs
    `income_basis()` over the income evidence (`_span()` joins the spans),
    trying `_FAMILY_BASIS` first and then `_INDIVIDUAL_BASIS`:

    | | Whole family | Only my own |
    |---|---|---|
    | en | family income | my income |
    | hi | परिवार की आय | मेरी आय |
    | te | కుటుంబ ఆదాయం | నా ఆదాయం |

  - **Forms the reader misses.** Running `income_basis()` on them gives no
    basis:
    - en: "my own income". The pattern needs "income" right after "my".
    - hi: "मेरी अपनी आय", "मेरा वेतन", and "हमारी आय" (our income; English
      "our" does count as family).
    - te: "నా సొంత ఆదాయం", "నా ఒక్కరి ఆదాయం", "నా సంపాదన", "నా ఆదాయము",
      "మా ఆదాయం" (our income) and "మా ఇంటి ఆదాయం".

    So the labels can say "own", but the words never do. matcher.py is
    frozen, so the reader was not changed.
  - **A confirming reply adds its words (`corrections.py`).**
    - Under #17, a parsed reply with the same value understand() had read
      counted as a confirmation and kept only the extracted evidence. But
      the income question is a refinement exactly when understand read the
      amount and no basis, so "family income 1.5 lakh" would have been
      dropped.
    - Now a confirming reply's words are added to that evidence
      (`with_words()`). The matcher reads both, as it would if both were
      typed in the description.
    - This applies only to follow-up answers. An explicit correction has no
      words, and still keeps the extracted evidence alone.
  - **The next field (`main.py`).** When the field
    `select_clarifying_field()` picks was already asked, it is called again
    on a copy of the matches (`unasked_matches()`, a deep copy) with the
    asked fields removed from each scheme's `blocking_fields`.
    - The 3-round cap and the 0.5 minimum score are unchanged. Below the
      minimum there is no question.
    - The matches themselves are not changed; the results are built from
      them.
    - matcher.py is not edited.
- **Why:** two of #17's consequences.
  - A bare income reply couldn't settle a family-income cap.
  - An asked field that still blocked ended the questions, even when
    another field blocked.
- **Evidence:**
  - **Unchanged without answers:** `/match` was run on the 98 cached queries
    that need no LLM call, against two baselines saved from the working
    tree (with #17) before any change, with `UNIT_GUARD` off and on, and
    with no allowed paths.
  - **Result (2026-12-02, `scripts/check_match_unchanged.py`, no
    `--allow`):** baselines saved 2026-12-02 at `f248e1b` plus the
    uncommitted #17 changes.
    - `UNIT_GUARD` off: 118 cached queries; 98 answered from cache and 20
      refused (they would need an LLM call). All 98 compared were
      **identical**: 0 allowed and 0 unexpected differences.
    - `UNIT_GUARD` on: the same (98 identical).
  - **The words, checked against the real reader:**
    `tests/backend/test_income_basis.py` reads `income-basis.json` and runs
    every choice through `income_basis()` and `answers.parse()`. Amounts are
    over and under the cap, in each language's digits ("१.५ लाख",
    "౮౦,౦౦౦"). The missed forms above are pinned as reading no basis.
  - **The real matcher, on fixture schemes** (a 1,00,000 family cap, and an
    individual cap added in the test), through `answers.split()` and
    `corrections.apply()`:
    - family income over a family cap: **fail**, so not_eligible; under:
      **pass**. In all three languages.
    - own income over a family cap: **fail** (the matcher's rule: one
      person's income alone is over); under: **unknown**, and income is
      not asked again (the basis is known).
    - own income under an individual cap: pass; over: fail.
    - family income under an individual cap: pass; over: unknown.
    - a bare amount: **unknown**, still blocking as a refinement.
    - a reply repeating the amount understand read without a basis, now
      with "family income": fail. A bare reply keeps the basis the
      description gave.
    - through `/match` with understand, retrieval and explain stubbed: the
      refinement question, then not_eligible after "family income 1.5
      lakh".
  - **The next field:** `tests/backend/test_followups.py` with match
    stubbed:
    - an asked field that still blocks makes way for the next one;
    - the 0.5 minimum (1/3 asks nothing, 1/2 asks);
    - the 3-round cap;
    - the next field phrased by its own kind;
    - the pick running on a copy that leaves the matches unchanged.

    `test_main.py`'s round-2 test now expects the tied field (state)
    instead of no question.
  - **vitest:**
    - the choices show only for the income question, in the search's
      language;
    - a choice puts its words in the box, and switching replaces them;
    - the text sent is the box's text;
    - the words alone can't be sent;
    - the table has both choices for every UI language.
- **Statuses:** **can change a status only through answers.**
  - **Income:** a reply with the family or own-income words can now decide
    an income cap: fail over it, or pass under a family cap with family
    income. Before, the same bare reply left it unknown.
  - **A confirming reply** adds facts the person typed; it never removes
    any. If the reply and the description disagree ("our family" in the
    description, "my income" in the reply), the reader takes family first,
    as it would with both in the description.
  - **The next field:** more questions can be asked (still at most 3). A
    status changes only through the answers to them.
  - **No answers:** nothing changes (see the result above).
- **Consequences to know:**
  - **The Hindi and Telugu labels are my translations.** The words that are
    sent were checked against the reader; the labels are only shown. A
    native speaker should check them.
  - **Words the person changes** may stop being read: "my own income 1.5
    lakh" reads as no basis, and the panel then shows neither choice as
    chosen.
  - **A monthly amount with the words** ("family income 10,000 a month")
    doesn't parse. It is appended for understand() to read, as in #17.
  - **Cost:** the next field is one more small `phrase_question()` call,
    often cached. Nothing else changes.
- **Measuring it.** No evaluation was run.
  `python scripts/evaluate_e2e.py --split dev` still measures round 1 only,
  which this change leaves alone (0 LLM calls). None of the 3 dev clarify
  rows picks income (gold_082 state, gold_099 occupation, gold_086 none),
  so the income choices can't be measured on dev without new scripted
  replies, as in #17.

## 19. "How we checked this": each card's checks

- **What changed:**
  - **API (`main.py`):** every result gains `checks`, one entry per typed
    condition `match()` evaluated for that scheme: `{field, outcome,
    your_value, rule_text, rule_verbatim, decisive}`. It is built by
    `scheme_checks()` from the matcher's conditions:
    - **`field`:** the matcher's condition name (age, income, land,
      category, state, ...);
    - **`outcome`:** the condition's `result`;
    - **`your_value`:** its `profile_value` (for category, an object of the
      caste, minority and disability values known);
    - **`rule_text`:** its `source_span`, the constraint record's
      provenance;
    - **`decisive`:** its `decisive` flag.
  - **Order:** fails, then passes, then unknowns; within each, the matcher's
    order.
  - **`rule_verbatim`** uses `is_grounded()` against eligibility_text, like
    the other verbatim flags. The matcher joins a rule's list of spans with
    " | ", and that joined string never occurs in the scheme's text. So
    `rule_quote()` checks such a span part by part and shows it joined with
    " … ".
  - **Frontend:** a "How we checked this" accordion, first on each
    `SchemeCard` (`src/components/check-list.tsx`, with labels and values
    in `src/lib/checks.ts`). Each row has:
    - an icon of its own shape (circled check, cross or question mark) and a
      word ("Passed", "Doesn't match", "Couldn't check"), so the outcome
      never rests on colour;
    - a plain-language label;
    - "You said: …", or "You didn't say.";
    - the rule quoted, with the usual "(our reading of the scheme text —
      verify on the official page)" when `rule_verbatim` is false, or "From
      the scheme's details; its text has no sentence for this." when there
      is no rule text.

    A non-decisive row is smaller and fainter, and says in words that it
    doesn't decide the result alone. The adapter keeps the server's order
    and drops a check with an unknown outcome rather than reinterpreting
    it. An older server's missing list becomes `[]`. The offline mock
    carries checks.
- **Why:** a card said which status a scheme got, but not which of the
  person's facts were checked against which rule (Khushi's clause-by-clause
  card).
- **What the corpus holds** (a read-only scan of the 2,045 constraint
  records on 2026-12-02, before writing any code):
  - every provenance span present is word for word in its scheme's
    eligibility text, so `rule_verbatim` is almost always true;
  - 56 rules have a list of spans (`not_availing_other_scheme` 36,
    `requires_bocw_registration` 12, `bpl_household` 8), which is why lists
    are checked part by part;
  - the only check without a span is state (867 records, central schemes
    included). It comes from the scheme's level and state, not a sentence,
    so `rule_text` is null and the card says so;
  - only `not_availing_other_scheme` can be non-decisive (when no prior
    benefit is stated).
- **Evidence:**
  - **Every existing field unchanged:** `scripts/check_match_unchanged.py`
    on every cached query. The script runs on copies of the understand and
    generate caches, refuses any call that would need an LLM, and checks
    that the copies weren't written. Baselines were saved before any change
    from `ee257c2`, with `UNIT_GUARD` off and on; the guard-on one was
    re-saved from HEAD's `main.py` in a scratch copy, because the first
    save overlapped the edit (it had no `checks` either). The only allowed
    paths were `results[0].checks` to `results[9].checks`.
  - **Result (2026-12-02):** 121 cached understand-v4.1 queries; 101
    answered from cache and 20 refused (they would need an LLM call).
    - `UNIT_GUARD` off: of the 101 compared, 0 were identical, 101 had
      only allowed differences and 0 had unexpected differences.
    - `UNIT_GUARD` on: the same.
    - In both runs, all 1,010 allowed differences (101 responses × 10
      results) are `added results[i].checks`. None is a changed or removed
      value, so every existing field (status, reason, caveats, verbatim
      flags, profile_confidence, the question, the notice) is identical.
  - **API tests** (`tests/backend/test_checks.py`, 16 tests): understand,
    retrieval and explain stubbed, and the real matcher on
    `fx-old-age-pension`:
    - its five checks in order (income fail; age and state pass; BPL and
      not-availing unknown);
    - the person's values and the scheme's own sentences;
    - state with no rule text;
    - not-availing as the only non-decisive check;
    - the whole response identical with `scheme_checks` stubbed to `[]`,
      apart from `checks`, and the matcher's conditions unchanged;
    - no checks for a scheme with no constraint record;
    - the JSON keys;
    - `rule_quote()` on single, whitespace-different, unmatched and joined
      spans;
    - a joined list from a real record;
    - the matcher's order kept within each outcome.
  - **vitest** (15 tests): the adapter (order, every other field unchanged,
    unknown outcomes dropped, defaults for missing flags, category values,
    empty rule text, the mock), and the rows in jsdom (order; icon and word
    on every row, with three different shapes; label, "You said" and
    quote; the verbatim flag; no rule text; the non-decisive row and its
    words), plus every label and value format.
- **Statuses:** **display only; cannot change a status.** `checks` is built
  after `finalize()` sets each status, from the matcher's conditions, which
  it only reads. Nothing else reads it: not the matcher, not `explain()`,
  not post-processing, and not the frontend's sorting or counts.
- **Consequences to know:**
  - **A downgraded card can show only passes.** When post-processing moves
    an eligible scheme to needs checking (a stricter bound in its own text,
    #5), every typed check may still say "Passed". The reason and
    "Conditions to check" say why. **Resolved by #20,** which also found
    five other paths that do the same.
  - **"You said" shows what the matcher read,** including a value it didn't
    use (low confidence makes the check "Couldn't check").
  - **Labels are English,** like the rest of the page's own text.
- **Measuring it:** nothing to measure on the gold set: no status changes.
  No evaluation was run.

## 20. Why a card needs checking: one more row in "How we checked this"

- **The problem:** a scheme could show "needs checking" while every row
  under "How we checked this" (#19) said "Passed", or while it had no rows
  at all. The person saw a contradiction.
- **Every path to needs_checking with no decisive "Couldn't check" row**
  (read from the code on 2026-12-02; a decisive unknown condition always
  has its own row):
  1. **No constraint record, or a failed extraction** (`matcher.py`
     `evaluate_scheme`, the early return): nothing is checked, so there are
     no rows at all.
  2. **`person_level_pass`** (matcher): no decisive pass but the state;
     reason `NOTHING_ABOUT_YOU`.
  3. **`bocw_gate`** (matcher): the only checks about the person that pass
     are board-registration gates, and the scheme has residual conditions;
     reason `GATE_ONLY_REASON`, `own_conditions` = those residuals.
  4. **`residual_touch`** (matcher): one of the person's other facts is
     within similarity 0.48 of a residual condition of an eligible scheme.
  5. **`explain()`'s `relevant_unverified`** (`generate.py`, through
     `postprocess.collect`): the model pairs a fact with an unchecked
     condition of an eligible scheme, and its validated status is
     needs_checking. Not in the request's list.
  6. **The stricter-bound downgrade** (`postprocess.finalize`, rules c and
     d, #5): an unchecked condition states a stricter bound than a passed
     check, and the person's answer doesn't meet it or isn't confident.

  Nothing else produces needs_checking: `finalize()` only downgrades
  eligible, the unit guard and corrections run before the matcher, and
  `explain()` keeps the matcher's status otherwise. **not_eligible** comes
  only from a decisive fail in the matcher (`finalize()` never produces it,
  and `explain()`'s status for it is the matcher's), so a not_eligible card
  always has a "Doesn't match" row.
- **What changed:**
  - **API (`main.py`):** `status_check()` adds one row, last, to a
    needs_checking result that has no decisive check that didn't pass. The
    row has outcome "unknown", `decisive` true, and a `field` for its path:

    | Path | `field` | `your_value` | `rule_text` |
    |---|---|---|---|
    | 1 | `no_checkable_rules` | null | null |
    | 2 | `nothing_about_you` | null | null |
    | 3 | `registration_gate` | null | the first own condition listed in caveats, else the first |
    | 4 | `other_condition` | the fact (closest pair) | the residual it touches |
    | 5 | `other_condition` | the fact, as generate.py words it | the paired condition (first pair) |
    | 6 | `stricter_limit` | the person's answer as generate.py words a fact (e.g. "age: 60"), or null | the stricter clause |

    `rule_verbatim` comes from `rule_quote()`, so `is_grounded()` against
    eligibility_text, like every other check. Each path is read from data
    the pipeline already has: the matcher's `note`, `reason`,
    `own_conditions` and `residual_touches`, the explanation's
    `relevant_unverified`, and for path 6 the trigger
    `postprocess.caveats_for()` returns. It is a pure function of the
    scheme's match, the profile and the confidences, so calling it again
    with `finalize()`'s inputs gives the same clause.
  - **The invariant:** `status_unexplained(status, checks)`. Every
    needs_checking result has a decisive check that didn't pass, and every
    not_eligible result a fail.
  - **`scripts/check_match_unchanged.py`** checks the invariant on every
    cached answer and lists each result that breaks it (query label, index,
    status, scheme slug; never text). It then exits 1; `--save` only lists
    them.
  - **Frontend:** labels for the five fields (`src/lib/checks.ts`). A row
    about the scheme rather than the person (`no_checkable_rules`,
    `nothing_about_you`, `registration_gate`) has no "You said" line. A
    why-row with no rule text doesn't get the "its text has no sentence for
    this" note, which is about a check's source.
- **Why:** the card must not show a status its own rows contradict.
- **Evidence:**
  - **Baselines** were saved before any change, from `c1a6b4a`, with
    `UNIT_GUARD` off and on (no uncommitted changes under `backend/` or
    `scripts/`).
  - **The contradiction before the change:** in both baselines, 62 of the
    1,010 results (in 40 of the 101 answered queries) were needs_checking
    with no decisive row that didn't pass. 13 of them had no rows at all.
    No not_eligible result lacked a fail row.
  - **After (2026-12-02):** `scripts/check_match_unchanged.py` with an
    allow-file of the 80 exact paths `results[0..9].checks[0..7]`. 121
    cached understand-v4.1 queries: 101 answered from cache and 20 refused
    (they would need an LLM call).
    - **`UNIT_GUARD` off:** of the 101 compared, 61 identical and 40 with
      only allowed differences; 0 unexpected. **Checks invariant: 0 of
      1,010 results contradict their status.** Exit 0.
    - **`UNIT_GUARD` on:** the same, with the same 62 differences.
    - **All 62 allowed differences are `added`,** each at index
      `len(old checks)` of its result, so a row appended last. They land on
      exactly the 62 results that broke the invariant before, and on no
      other.
    - **Every other field is identical:** from a scratch save of the new
      responses (outside the repo), every result's fields other than
      `checks`, and every old row in `checks`, equal the baseline's.
    - **The rows by path:** `nothing_about_you` 29, `no_checkable_rules`
      13, `registration_gate` 10, `other_condition` 9 (paths 4 and 5; the
      response doesn't say which) and `stricter_limit` 1. All are "unknown"
      and decisive. 20 have a `rule_text`; 19 are word for word in the
      scheme's text, and one `other_condition` condition is not, so it
      shows the "verify on the official page" note.
  - **API tests** (`tests/backend/test_status_checks.py`, 23 tests): the
    real matcher and postprocess on fixture schemes, with understand,
    retrieval and explain stubbed:
    - one test per path: no record and a failed extraction; only the state
      (`fx-open-to-all`); registration only (`fx-bocw-education`); a fact
      close to a condition, and the closest of two (`fx-farmer-support`);
      an `explain()` pair; a stricter limit on age (60 against 18-59) and on
      disability (45% against "more than 80%");
    - a clause not word for word in the scheme's text gets
      `rule_verbatim` false;
    - no row where a typed condition already says why (decisive unknowns,
      an income fail), or for an eligible scheme;
    - the row comes last, and with `status_check` switched off the whole
      response is otherwise identical, with the matcher's results unchanged;
    - `status_unexplained()` on nine cases.
  - **The invariant on every stubbed `/match` response:** an autouse
    fixture in `tests/conftest.py` checks every response a test builds and
    fails the test at teardown. A test whose stubbed matcher returns
    results the real one never would opts out with
    `@pytest.mark.synthetic_matches` (registered in `pytest.ini`): the
    follow-up tests, whose stub returns needs_checking with no conditions,
    and the two tests that switch checks or the row off on purpose. The
    fixture was itself checked: with `status_check` switched off for the
    whole suite, it fails all 11 tests that reach these paths.
    **Changed in #21:** the follow-up tests no longer opt out. Their stub
    now returns the real matcher's shapes, so only the two switch-off tests
    still do.
  - `test_checks.py`'s no-record test now expects the
    `no_checkable_rules` row instead of no checks.
  - **vitest** (6 more tests, and the labels test extended to the five
    fields): an `other_condition` row with
    "You said" and the quote; a `stricter_limit` row with no value still
    says "You didn't say."; the three rows about the scheme have no "You
    said" line; an ordinary check with no rule text keeps its note; the
    adapter passes the row through unchanged; the offline mock keeps the
    invariant.
- **Statuses:** **display only; cannot change a status.** The row is built
  after `finalize()` sets each status, from data it only reads
  (`caveats_for()` is a pure function). Nothing reads `checks`.
- **Consequences to know:**
  - **One row per card,** even when several facts touch several
    conditions: the closest pair (path 4) or the model's first pair
    (path 5). "Conditions to check" still lists every condition.
  - **Path 5 rests on the model's pairing,** which the validator checks for
    form (a real condition, a real fact, not a fact already checked) but
    not for meaning.
  - **"You said" for paths 5 and 6** uses generate.py's wording of a fact
    ("age: 60", "annual income ₹1,50,000"), and the English text of an
    "other fact".
- **Measuring it:** nothing to measure on the gold set: no status changes.
  No evaluation was run.

## 21. Date of birth → age (`backend/app/dob.py`, behind `DOB_AGE`)

- **The gap:** frozen understand-v4.1 extracts an age only when the person
  states one. "I was born on 11 November 1987" leaves the age null, so every
  age condition stays unknown. understand.py is unchanged.
- **What** (2026-12-03; uncommitted at the time of writing): a new module
  that works out the age in code. It runs only when the environment variable
  `DOB_AGE` is exactly `"1"`, and only when understand() left the age null.
  - **Order in `main.py`:** understand → unit guard → dob → answers and
    corrections. A parsed answer and an explicit correction are applied after
    it, so an explicit correction always wins.
  - **Where a date counts:**
    - **In the description** (`dob.apply`), only with a birth cue in the
      same sentence: born, birth (birthday, date of birth), DOB / D.O.B.,
      जन्म (जन्मतिथि, जन्मदिन), జన్మ, పుట్టిన or పుట్టాను. A sentence ends
      at ".", "!" or "?" before a space, or at "।", "॥" or a line break. A
      full stop inside a date or a cue ("11.11.1987", "D.O.B.") doesn't end
      one. If the sentence names a relative, the date is skipped, because it
      may be someone else's birthday. The relatives: son, daughter, wife,
      husband, mother, father, child and the like, in English and Hindi as
      whole words, and in Telugu as word starts, so case endings still match.
    - **As the reply to a follow-up question about age**
      (`answers.split(..., dates=True)`, which calls `dob.from_reply`): a
      bare date counts, because the question is the cue. A relative in the
      reply still rules it out. The age becomes a correction, like a parsed
      number, with the date span as its evidence.
    - A reply that doesn't count goes to the description, as before.
  - **Formats:**
    - with a month name: "11 November 1987", "11 Nov 1987", "11th Nov,
      1987" and "Nov 11, 1987";
    - numeric, with the same separator twice: "11/11/1987", "11-11-1987"
      and "11.11.1987";
    - ISO: "1987-11-11";
    - English, Hindi and Telugu month names, with both nukta spellings of
      फ़रवरी;
    - Devanagari and Telugu digits.

    The year must have four digits, and a date inside a longer run of digits
    is not read.
  - **Ambiguous numeric dates:** India writes the day first, so the
    day-first reading gives the value. When both readings are real dates
    and give different ages, the confidence is "low"; otherwise "high". The
    matcher uses only "high" and "medium", so a low-confidence age check is
    unknown and can never fail.
  - **The age:**
    - It is counted in whole years on today's date in India (UTC+5:30,
      Asia/Kolkata's fixed offset, with no tzdata dependency).
      `dob.CLOCK` gives the date, and tests replace it.
    - A 29 February birthday counts from 1 March in other years.
    - A future date, an age under 1 or an age over 110 is rejected.
    - If the dates that count give different ages, no age is filled.
  - **Evidence:**
    - It is the exact span of the person's text: the date, plus the nearest
      cue in its sentence when there is one ("born on 11 November 1987").
      So `shown_evidence` grounds it.
    - `ProfileField.source` is the new value `"derived"`.
    - A derived field's evidence is checked against everything the person
      wrote: the query and every answer.
    - An explicit correction or a parsed number reply to the age question
      makes the source "corrected" again. That includes a correction that
      confirms the derived value.
  - **`corrections.apply`** takes `confidence_for`, so an age read from an
    ambiguous date reply enters at "low" instead of "high".
  - **Logging:** one line per fill, with the confidence only. It never logs
    the date, the age or the text.
  - **Frontend:**
    - The panel shows "Worked out from your date of birth: '…'" with a
      calendar icon, quoting the date span.
    - The age can be edited like any other field, and the edit goes out as
      a correction.
    - The adapter passes `"derived"` through and reads an unknown source as
      `"extracted"`.
  - **`scripts/check_match_unchanged.py`:**
    - It takes `--dob-age`, and without it sets `DOB_AGE` to "0", so the
      shell's environment can't leak in.
    - The baseline records the flag, and a note is printed when a run's flag
      differs from it.
  - **`scripts/check_dob.py`** (new, read-only):
    - It reads `data/cache/understand.jsonl`, one entry per cache key with
      the last line winning, as the cache does.
    - It counts entries whose age is null and whose text has a date, with a
      cue and without one.
    - For each, it shows what dob.py would fill or why not.
    - Entries are named by gold id or cache key, never by text or date.
    - It makes no LLM call and writes nothing.
- **The follow-up tests' stub** (`tests/backend/test_followups.py`) now
  returns results shaped as the real matcher's:
  - With no fields to check, it gives the no-record shape: needs_checking,
    with `reason` and `note` "no constraint record (no eligibility text)".
  - A field that still blocks gives needs_checking, with that field's
    condition unknown and decisive.
  - With only the state, it gives `NOTHING_ABOUT_YOU`.
  - Otherwise, it gives eligible with passing conditions.

  The file no longer opts out of the checks invariant (#20), so the
  invariant is checked on its 24 results. Only the two tests that switch
  checks or the why-row off on purpose still opt out. `tests/conftest.py`
  and `pytest.ini` say so. With `status_check` switched off, a follow-up
  test fails, so the opt-out's removal has teeth.
- **Why:** a person who writes their date of birth instead of their age
  should get their age conditions checked, without unfreezing
  understand.py.
- **Evidence:**
  - **Corpus scan** (`scripts/check_dob.py`, 2026-12-03, ages counted on
    that date):
    - 222 cached understandings, 121 of them understand-v4.1 (what `/match`
      reads): age empty 98, given 23.
    - Age empty and a date in the text: **2**, both **without** a birth cue
      (`cache:351422d35c97` and `cache:ba1fa46a05bd`). So dob.py fills
      nothing.
    - Age given and a date in the text: none.
    - Other prompt versions: 101 entries, none with a date.
    - So, as with #14, the gap hasn't shown in the cached queries yet. The
      module closes a gap the frozen extractor leaves open.
  - **`/match` unchanged** (`scripts/check_match_unchanged.py`):
    - Baselines were saved before any change, from `43ec4b6`, with
      `UNIT_GUARD` off and on and no uncommitted changes under `backend/` or
      `scripts/`.
    - After the change, on 121 cached understand-v4.1 queries, 101 were
      answered from cache and 20 refused (they would need an LLM call).
    - The four runs:

      | `UNIT_GUARD` | `DOB_AGE` | Compared | Identical | Unexpected | Invariant breaks |
      |---|---|---|---|---|---|
      | off | off | 101 | 101 | 0 | 0 of 1,010 |
      | on | off | 101 | 101 | 0 | 0 of 1,010 |
      | off | on | 101 | 101 | 0 | 0 of 1,010 |
      | on | on | 101 | 101 | 0 | 0 of 1,010 |

      Each exited 0. Flag on is identical too, because no cached query has a
      cued date of birth.
  - **Tests** (`tests/backend/test_dob.py`, 93 tests, none reading
    `data/`):
    - **Formats:** every format above, with each date's evidence exact and
      grounded through `main.shown_evidence`. Also every month spelling,
      including the nukta variants.
    - **Birthday edges:** the day before, on and after a birthday.
    - **The leap day:** born 29 February 2000. On 28 February 2027 the age
      is 26, on 1 March 2027 27, on 28 February 2028 27, and on 29 February
      2028 28. "29 Feb 2001" is not a date.
    - **The clock:** `today_in_india` at 18:29 and 18:30 UTC.
    - **Rejected:** a future date, tomorrow, an age of 111 or under 1.
      Ages of exactly 110 are kept.
    - **Ambiguity:** low when the two readings give different ages, high
      when they give the same age or only one reading is a real date.
    - **Cues and relatives:** a relative skipped in English, Hindi and
      Telugu; a relative in another sentence is fine; no cue in the
      description gives no age; dates that disagree give no age.
    - **The reply path:** a bare date gives the age; non-counting replies
      go to the description; without the flag a date reply is a text, as
      before.
    - **`/match` with stubs on a fixture old-age pension:**
      - a date of birth in the description gives a derived, high-confidence
        age, and the age check passes;
      - with the flag unset or "0", dob.apply and from_reply would fail the
        test if called, and there is no age;
      - an explicit correction overrides the derived age, and the age check
        then fails;
      - an extracted age is kept;
      - a date reply gives a derived age and isn't appended to the
        description;
      - an ambiguous date gives a low-confidence age, an unknown age check
        and needs_checking;
      - editing a derived age makes it corrected;
      - the JSON carries `"derived"`.
    - **Property test:** 400 random ambiguous dates, at low confidence,
      against six age-bound schemes. No age check fails and no scheme is
      not_eligible. The same ages at high confidence fail more than 100
      times, so the test has teeth.
    - `check_dob.outcome` for each reason.
  - **vitest:**
    - the panel shows "Worked out from your date of birth:" with the quoted
      date and no "From your words";
    - a derived age can be edited and is sent as a correction;
    - the adapter keeps `"derived"`.
- **Statuses:** **can change a status only when on.**
  - **Off (the default):** `main.py` never calls `dob.apply`, and
    `answers.split` gets `dates=False`, so output is unchanged. This is
    tested, and checked on the 101 cached queries.
  - **On:** a filled age reaches the matcher. At high confidence, unknown
    age checks can become passes or fails, so a scheme can move from
    needs_checking to eligible or not_eligible. At low confidence the age
    check stays unknown, so it can't fail a condition (property test).
- **Consequences to know:**
  - **Only the listed cues count.** "पैदा हुआ" ("was born") is not one, so
    a Hindi date with only that phrase is not read. **Resolved by #22,**
    which adds it.
  - **A cue doesn't prove it's the person's own birth date.** A date in the
    same sentence as "birth certificate" counts. **Resolved by #22:** a
    document's name is no cue, and an event word next to a date skips it.
  - **Telugu relatives are matched as word starts,** so a word that only
    begins like one (అమ్మ…) also skips the date. Skipping is the safe
    direction: the age stays unknown.
- **Not done:**
  - The evaluation scripts don't apply the flag, so there is no dev
    measurement. Measuring it needs the scripts to take the flag, and an
    evaluation run with the owner's go-ahead.
  - The test split must not be re-scored.

## 22. A document's or an event's date is not a date of birth (narrows #21, behind `DOB_AGE`)

- **The gap in #21:** a birth cue anywhere in a sentence made every date in
  it count. "my birth certificate was issued on 5 June 2010" gave an age of
  16, and "DOB 11/11/1987, Aadhaar issued 3/4/2015" gave no age, because
  its two dates disagreed.
- **What** (2026-12-03; uncommitted at the time of writing), all in
  `backend/app/dob.py`:
  - **"birth" in a document's name is not a cue** (`_DOC_NAME`):
    - birth certificate, birth cert, birth-certificate;
    - जन्म प्रमाण पत्र (or प्रमाणपत्र);
    - జనన / జన్మ ధృవీకరణ పత్రం.

    A cue inside one of these is dropped before anything else.
  - **A date with an event word right next to it is skipped**, in a reply
    too:
    - **The event words** (`_EVENT_EN`, `_EVENT_HI`, `_EVENT_TE`):
      - English: issued, dated, registered or registration, applied or
        application, received, valid or validity, and expiry, expires or
        expired;
      - Hindi: जारी, दिनांकित, पंजीकृत, पंजीकरण, पंजीयन, आवेदन, प्राप्त,
        मान्य, वैध, वैधता, समाप्ति;
      - Telugu: జారీ, నమోద…, దరఖాస్తు, స్వీకరించ…, అందుకున్న, అందింది,
        చెల్లుబాటు, గడువు. Telugu words match from a stem to the end of the
        word, because endings attach (నమోదైన, జారీచేసిన).
    - **Which side:** English puts the word before its date ("issued on
      3/4/2015"). Hindi and Telugu put it before or after ("जारी करने की
      तिथि 3/4/2015", "3/4/2015 को जारी", "2015న జారీ"). So an English word
      after a date doesn't claim it: in "DOB 11/11/1987 issued on 3/4/2015",
      1987 still counts.
    - **"Right next to":** at most three linking words may stand between
      (`_LINKS`: on, the, date, till, को, की, तिथि, న, తేదీ, చేసిన, …). Any
      other word, a comma or any other clause mark breaks the link.
  - **Of several dates in a sentence, only the one at the cue counts.**
    Each cue belongs to the nearest date in its sentence that isn't a
    document's. A date that no cue belongs to doesn't count. In a sentence
    with no cue, every date in a reply still counts, as before.
  - **New cues:** पैदा हुआ / हुई (and हुए), जन्मा / जन्मी, జన్మించాను /
    జన్మించింది. जन्मा, जन्मी and the Telugu ones already began with the
    जन्म / జన్మ cue.
  - **Cues match to the end of their word,** so evidence that ends at a cue
    after the date ends at a word: "11/11/1987 को जन्मा", not "… को जन्म".
    Display only.
  - **A danda ends a word.** `_INDIC` used to span the whole Devanagari
    block, danda included. So with no space after a danda, #21 missed a
    relative or a cue right after it. "मैं किसान हूँ।बेटी का जन्म 11/11/2010
    को हुआ" read the daughter's 16 as the person's age; it now gives none.
    `_INDIC` now covers letters and signs only. It was needed anyway, so
    that a whole-word cue never runs on into a danda.
  - **`candidates()`** reports two more flags per date: `document` and
    `attached`. **`counts()`** is the one rule for whether a candidate is
    the person's own date of birth, and `_find()` and
    `scripts/check_dob.py` both use it.
  - **`scripts/check_dob.py`** gives one more reason: "a document or event
    word is next to the date (issued, registered, valid till, ...)".
- **Why:** before turning `DOB_AGE` on, dates that belong to documents and
  events must not become ages. A wrong high-confidence age can fail an age
  condition, while a missed one only leaves it unknown.
- **Evidence:**
  - **Baselines** were saved before any change, from `02f5a28` (#21
    committed), with no uncommitted changes under `backend/` or `scripts/`:
    `UNIT_GUARD` off and on × `DOB_AGE` off and on. Each had 101 answered,
    20 refused and 0 invariant breaks.
  - **Corpus** (`scripts/check_dob.py`, 2026-12-03): unchanged from #21.
    121 v4.1 entries; age empty 98; 2 with a date, neither cued, so none is
    filled. A read-only count over all 222 cached understandings found 2
    dates in all, neither next to an event word nor in a cued sentence, and
    no entry with several dates. The cache file was unchanged.
  - **`/match` unchanged** (`scripts/check_match_unchanged.py`, each run
    against the baseline with the same flags):

    | `UNIT_GUARD` | `DOB_AGE` | Compared | Identical | Unexpected | Invariant breaks |
    |---|---|---|---|---|---|
    | off | off | 101 | 101 | 0 | 0 of 1,010 |
    | off | on | 101 | 101 | 0 | 0 of 1,010 |
    | on | off | 101 | 101 | 0 | 0 of 1,010 |
    | on | on | 101 | 101 | 0 | 0 of 1,010 |

  - **Tests** (`tests/backend/test_dob.py`, 140, up from 93):
    - **The three asked for:**
      - "my birth certificate was issued on 5 June 2010" gives no age, as
        a description or a reply;
      - "I was born on 5 June 1987 and got my birth certificate on 2 March
        2001" gives 39, evidence "born on 5 June 1987";
      - "DOB 11/11/1987, Aadhaar issued 3/4/2015" gives 39, evidence "DOB
        11/11/1987".
    - **Document names:** six, in English, Hindi and Telugu, with no cue
      left in any.
    - **Event words:** 16 sentences in three languages, before and after
      the date, with Devanagari and Telugu digits. Each has a birth cue in
      its sentence, and each gives no age. Also Telugu endings that change
      the stem.
    - **Direction and links:** an English word after a date, a comma
      breaking the link, and more than three linking words.
    - **Several dates:** three sentences in which only the date at the cue
      counts. Two dates with their own cues that disagree still give none.
    - **The new cues,** each with its whole-word evidence. Relatives are
      still ruled out with each of them.
    - **The danda:** with no space after it, a relative and a cue are read.
    - **`check_dob.outcome`:** the document reason, a birth certificate,
      and the date at the cue being filled.
    - **Property test** (`test_a_date_used_only_with_a_document_word_never_gives_an_age`):
      - 1,500 generated sentences: an event word in English, Hindi or
        Telugu, before or after a date. The date comes in any format and
        script, with up to three linking words, and is led by nothing, a
        document's name, or a real birth cue.
      - None gives an age from `from_description` or `from_reply`.
      - **The control:** the same sentence without the event word gives an
        age from `from_reply` every time, and from `from_description` every
        time it has a real cue (839 of the 1,500; the test requires more
        than 500). So the event word alone makes the difference.
      - It found one bug during development, before this was written:
        Telugu event words were cut at their stem, so the rest of the word
        broke the link.
    - **Teeth:** against `02f5a28`'s dob.py and check_dob.py, 39 of the new
      tests fail.
  - **Full suite:** 675 passed, 6 xfailed.
- **Statuses:** **can change a status only when on** (behind `DOB_AGE`,
  default off).
  - **Off:** `main.py` never calls dob, and output is unchanged (checked on
    the 101 cached queries, with the guard off and on).
  - **On:** mostly fewer ages are read, so age checks #21 would have passed
    or failed become unknown (needs_checking). A few more are read: the
    added cues, a cue right after a danda, and the date at a cue among
    several dates that #21 dropped as disagreeing. Those can pass or fail
    an age check. A low-confidence age still can't fail one.
- **Consequences to know** (also in README's limitations and
  PROJECT_STATUS §3.4 A):
  - **Only the listed cues count.** జనన తేదీ (Telugu "date of birth") is
    not one.
  - **Only the listed event words count.** A date next to another document
    word ("Aadhaar copy 3/4/2015") counts when a birth cue is in its
    sentence and it is the date nearest that cue. **Narrowed by #23:** in a
    description the cue must now be right next to the date, so "copy"
    breaks the link. A reply to the age question still reads it.
  - **A date of birth right next to an event word is skipped:** "DOB (as
    registered): 11/11/1987". That is the safe direction: the age stays
    unknown.
  - **"Nearest" is by characters,** so in a sentence with a cue between two
    dates, the closer date wins. A date of birth farther from its cue than
    another date loses to it. **Narrowed by #23:** in a description, only
    dates right next to a cue compete for it.
- **Not done:** no dev measurement: the evaluation scripts don't take the
  flag, and no gold row gives a date of birth. The test split must not be
  re-scored.

## 23. A birth cue counts only right next to its date (narrows #21, behind `DOB_AGE`)

- **The gap in #22:** a birth cue anywhere in a sentence still made a date
  in it count. "I was born in a village, my Aadhaar copy is 3/4/2015" gave
  an age of 11.
- **What** (2026-12-03; uncommitted at the time of writing), in
  `backend/app/dob.py`:
  - **Adjacency** (`_cue_next_to`, `_CUE_LINKS`, `_CUE_BREAK`): in a
    description, a cue counts only right next to its date, before or after
    it. At most three words may stand between them, and each must be a
    linking word:
    - English: on, the, of, is, was, in, my, date, I;
    - Hindi: को, का, की, के, है, था, थी, हुआ, हुई, हुए, तिथि, तारीख, दिनांक,
      मेरा, मेरी, मेरे, में, मैं;
    - Telugu: న, నా, నేను, తేదీ, తేదీన, నాడు, లో, ది.

    A colon, a dash or a bracket is not a word. A comma, semicolon, full
    stop or danda breaks the link.
  - **Which date a cue belongs to:** the nearest date it is next to that
    isn't a document's. A description's date counts only if a cue next to
    it belongs to it (`linked` in `candidates()`). So #22's rule for several
    dates still holds, among the dates next to a cue.
  - **Replies to the age question are unchanged:** a date counts unless a
    relative or an event word rules it out, or its sentence has a cue that
    belongs to another date (`attached`, as in #22). `counts()` states both
    rules. A date's evidence now uses the cue next to it first, then, as
    before, the cue in its sentence that belongs to it.
  - **"born in Ranchi on 11/11/1987" gives no age.** This was a choice.
    "Ranchi" is not a linking word, so it breaks the link.
    - **Why this way:** a content word between a cue and a date is usually
      what the date belongs to, as in "DOB card 3/4/2015" or "Birth record
      3/4/2015". Letting any three words through would read those dates
      again, and a wrong high-confidence age can fail an age condition.
    - **What it costs:** a missed age stays unknown. The follow-up question
      about age can still get it, and the same words as a reply give 39.
    - "born on 11/11/1987 in Ranchi" gives 39.
  - **New cues:**
    - The two-word cues come first, so they win over their first word:
      जन्म तारीख, जन्म दिनांक (and जन्म तिथि), జనన తేదీ, జన్మ తేదీ, పుట్టిన
      తేదీ, పుట్టిన రోజు.
    - Only జనన తేదీ reads a date #22 didn't. The others already counted
      through their first word (जन्म, జన్మ, పుట్టిన), but now a cue that
      follows its date is quoted whole in the evidence ("11-11-1987 నా
      పుట్టిన రోజు").
    - జనన alone stays no cue: it begins జనన ధృవీకరణ పత్రం, a birth
      certificate.
  - **`scripts/check_dob.py`:**
    - one more reason: "no birth cue next to the date (other words, more
      than 3 linking words, or a comma or full stop between)";
    - per scope, a count of entries with a date whose cue is in its
      sentence but not next to it, the dates #23 stopped counting.
  - **`docs/HANDOFF.md`:** commit messages carry no type prefix, as in
    `CLAUDE.md` rule 1. Docs only.
- **Why:** before turning `DOB_AGE` on, a date should count only when its
  own words say it is a date of birth. A cue elsewhere in the sentence is
  about something else.
- **Evidence:**
  - **Baselines** were saved before any change, from `7ad4402` (#22
    committed), with no uncommitted changes under `backend/` or `scripts/`:
    `UNIT_GUARD` off and on × `DOB_AGE` off and on. Each had 101 answered,
    20 refused and 0 invariant breaks.
  - **Corpus** (`scripts/check_dob.py`, 2026-12-03): unchanged. 121 v4.1
    entries, 98 with an empty age, and 2 with a date, neither cued. Dates
    with a cue in the sentence but not next to them: 0 in both scopes. The
    cache file was unchanged.
  - **`/match` unchanged** (`scripts/check_match_unchanged.py`, each run
    against the baseline with the same flags):

    | `UNIT_GUARD` | `DOB_AGE` | Compared | Identical | Unexpected | Invariant breaks |
    |---|---|---|---|---|---|
    | off | off | 101 | 101 | 0 | 0 of 1,010 |
    | off | on | 101 | 101 | 0 | 0 of 1,010 |
    | on | off | 101 | 101 | 0 | 0 of 1,010 |
    | on | on | 101 | 101 | 0 | 0 of 1,010 |

  - **Tests** (`tests/backend/test_dob.py`, 164, up from 140):
    - **The cases asked for:** "I was born in a village, my Aadhaar copy
      is dated 3/4/2015" gives no age, as do the same words without
      "dated", and with "and" for the comma. "I was born on 11 November
      1987" gives 39.
    - **"born in Ranchi"** gives none, against 39 for "born on 11/11/1987
      in Ranchi". The same in Hindi (गाँव में) and Telugu (ఊరిలో): a place
      between the cue and the date breaks the link, and a place outside
      them doesn't.
    - **Commas, full stops and dandas:** five sentences, the cue before
      and after.
    - **Three linking words** link, four don't. Also cues after the date in
      Hindi and Telugu.
    - **The added cues:** seven sentences, with their evidence. జనన alone
      is still no cue.
    - **Replies unchanged:** "born in Ranchi on 11/11/1987" gives 39 and
      the Aadhaar sentence gives 11.
    - **`check_dob.outcome`'s new reason.**
    - **Property test** (`test_a_date_away_from_every_cue_never_gives_an_age`):
      - 1,500 generated sentences in English, Hindi and Telugu, with the cue
        before or after the date, in any format and script.
      - Between cue and date: four to seven words (758), or up to three
        linking words with a comma (355) or a full stop or danda (387).
      - None gives an age from `from_description`.
      - **The control:** the same cue and date with up to three linking
        words give an age every time.
      - Every one of the 1,500 still gives an age as a reply, so replies
        are unchanged.
    - **Two #22 tests changed,** because their sentences put a non-linking
      word between a cue and its date:
      - the link-length test now reads "issued on the date of the
        05/06/1990 is my DOB";
      - in the #22 property test, the cued controls now have the cue next
        to the date, on the other side from the event word.

      No other existing test changed.
    - **Teeth:** against `7ad4402`'s dob.py and check_dob.py, 12 of the new
      or changed tests fail.
  - **Full suite:** 699 passed, 6 xfailed.
- **Statuses:** **can change a status only when on** (behind `DOB_AGE`,
  default off).
  - **Off:** dob never runs, and output is unchanged (checked on the 101
    cached queries, with the guard off and on).
  - **On:** mostly fewer ages are read, so age checks #22 would have
    passed or failed become unknown (needs_checking). జనన తేదీ reads a few
    more, which can pass or fail an age check. A low-confidence age still
    can't fail one.
- **Consequences to know** (also in README's limitations and
  PROJECT_STATUS §3.4 A):
  - **Any content word breaks the link,** so some real dates of birth are
    missed: "born in Ranchi on 11/11/1987", and "Date of birth as per my
    Aadhaar: 11/11/1987" ("Aadhaar" is not a linking word). The age stays
    unknown.
  - **Replies are as permissive as before:** "My Aadhaar copy is 3/4/2015",
    sent as the reply to the age question, gives 11, because the question
    is the cue.
  - **Only the listed cues count:** पैदाइश and జననం ("birth") are not
    cues.
- **Not done:** no dev measurement: the evaluation scripts don't take the
  flag, and no gold row gives a date of birth. The test split must not be
  re-scored.

## 24. Which feature flags are on: a start-up log line and `/health` (`main.py`)

- **What** (2026-12-03; uncommitted at the time of writing):
  - **`FEATURE_FLAGS`** in `main.py` lists every feature flag with the
    function that reads it: `unit_guard.FLAG` → `unit_guard.enabled` and
    `dob.FLAG` → `dob.enabled`.
    - `flag_states()` gives `{name: True/False}`.
    - `flags_line()` gives `flags: UNIT_GUARD=off DOB_AGE=on`.
  - **Start-up:** `lifespan` logs `flags_line()` once, on the
    "yojanamitra.api" logger in uvicorn's format. It runs right after the
    logging is set up and before the warm-up, so the line is there even if
    loading the index fails. `.env` is loaded when `main.py` is imported,
    before `lifespan` runs.
  - **`GET /health`** adds `"flags": flag_states()`, for example
    `{"UNIT_GUARD": false, "DOB_AGE": true}`. It is read on each request,
    as `/match` reads the flags.
  - **Both show names and on/off only.** They never show a variable's raw
    value, a key, another variable or anything a person typed. A flag is on
    only when its value is exactly `"1"`, as each module reads it, so
    `UNIT_GUARD=true` shows as off, because it is off.
  - **`tests/conftest.py`** now clears every flag in `FEATURE_FLAGS` before
    each test. Before, it cleared only `UNIT_GUARD`, although its comment
    said "feature flags start off … whatever the shell has set", so a shell
    `DOB_AGE=1` reached the tests.
    - With the old conftest and `DOB_AGE=1` set, all 699 existing tests
      still passed, so the leak was latent.
    - Two of the new tests fail under the old conftest and pass under the
      new one.
- **Why:** before turning `DOB_AGE` on, the person running the server
  should see at a glance which flags are on, and so should anyone checking
  a deployed server.
- **Evidence:**
  - **Baselines** were saved before any change, from `062c7a6` (#23
    committed), with no uncommitted changes under `backend/` or `scripts/`:
    `UNIT_GUARD` off and on × `DOB_AGE` off and on. Each had 107 answered,
    20 refused and 0 invariant breaks.
  - **The cache has grown since #23.** `data/cache/understand.jsonl` was
    last written at 12:36 on 2026-12-03, before this change began. It holds
    127 understand-v4.1 entries, against 121 before.
    - Per `scripts/check_dob.py`, 8 have an empty age and a date. 2 would be
      filled (39, high confidence), 3 are skipped because a relative is
      named, and 3 have no cue.
    - So the `DOB_AGE`-on baselines differ from the off ones. Each
      comparison below is against the baseline with the same flags.
  - **`/match` unchanged** (`scripts/check_match_unchanged.py`):

    | `UNIT_GUARD` | `DOB_AGE` | Compared | Identical | Unexpected | Invariant breaks |
    |---|---|---|---|---|---|
    | off | off | 107 | 107 | 0 | 0 of 1,070 |
    | off | on | 107 | 107 | 0 | 0 of 1,070 |
    | on | off | 107 | 107 | 0 | 0 of 1,070 |
    | on | on | 107 | 107 | 0 | 0 of 1,070 |

  - **Tests** (`tests/backend/test_flags.py`, 15). The lifespan runs with
    the retriever and the chunk texts stubbed, and `/health` with
    `provider_status` stubbed:
    - every `FLAG = "..."` a module in `backend/app/` defines is listed in
      `FEATURE_FLAGS`, and each test starts with all of them off;
    - **the start-up line,** for each of the four combinations and for a
      value that isn't exactly "1": one line, `INFO:` and then the flags.
      Its whole text matches `flags:( NAME=on|off)+`. Neither a fake key,
      another variable's value nor the raw flag value appears anywhere in
      the output.
    - **the line comes before the warm-up:** with a retriever that fails,
      startup raises, and the line is already in the log;
    - **`/health`:** `flags` for each combination, with booleans only and
      no other variable's value. A flag changed between two requests shows
      on the second.
  - **Full suite:** 714 passed, 6 xfailed. The same with `UNIT_GUARD=1
    DOB_AGE=1` set in the shell.
- **Statuses:** **observability only; cannot change a status.**
  `flag_states()` calls the same `enabled()` functions `/match` calls, which
  only read the environment. `/match` doesn't call `flag_states()`, and
  `/health` reads nothing `/match` writes.
- **Not done:** `/health` is still public (PROJECT_STATUS §3.4 and M1). The
  flags add two booleans to what it shows, and no secret.

## 25. The "unknown scheme" notice in the search's language (`main.py`)

- **What** (2026-12-03; uncommitted at the time of writing):
  - **`NOTICE`** in `main.py` holds the notice "We couldn't find a scheme
    called {name}. Here are schemes that may fit your situation." in en, hi
    and te. `scheme_notice(name, language)` fills in the name.
    - **Tamil, Bengali and anything else get English,** as they do for
      `generate.py`'s code-written reasons (`TEMPLATE_LANGUAGES`).
    - **The English text is unchanged,** character for character: it is the
      old f-string's text, with `{name}` filled by `str.replace`.
  - **`/match`** passes the request's `language` to `scheme_notice()`.
    `unknown_scheme_name()`, which decides whether there is a notice, is
    untouched.
  - **The rest of this task is in the frontend,** outside this log's scope,
    and listed for context. Every UI string moved into
    `frontend/src/lib/i18n.ts` in en, hi and te, with `<html lang>`, a
    "Search again" line, the Noto fonts and Indian number formatting (README
    "Languages"). All hi and te strings, these two notices included, are in
    `docs/TRANSLATIONS_REVIEW.md` for review.
- **Why:** PROJECT_STATUS M2. A person who picked Hindi or Telugu still read
  an English notice.
- **Evidence:**
  - **Baselines** were saved before any change, from `c4c2a346`, with no
    uncommitted changes under `backend/` or `scripts/`: `UNIT_GUARD` off and
    on × `DOB_AGE` off and on. Each had 107 answered, 20 refused and 0
    invariant breaks.
  - **The cached set has 5 queries with a notice:** 4 English
    (`cache:5882170ee7f6`, gold_089, gold_101, gold_104) and 1 Telugu
    (gold_102). Each one's language was read from its cache entry, and
    neither its text nor its notice was printed.
  - **`/match` unchanged except the Telugu notice**
    (`scripts/check_match_unchanged.py`, with one exact allowed path,
    `notice`):

    | `UNIT_GUARD` | `DOB_AGE` | Compared | Identical | Allowed (`notice`) | Unexpected | Invariant breaks |
    |---|---|---|---|---|---|---|
    | off | off | 107 | 106 | 1 (gold_102) | 0 | 0 of 1,070 |
    | off | on | 107 | 106 | 1 (gold_102) | 0 | 0 of 1,070 |
    | on | off | 107 | 106 | 1 (gold_102) | 0 | 0 of 1,070 |
    | on | on | 107 | 106 | 1 (gold_102) | 0 | 0 of 1,070 |

    The four English notices are byte-identical.
  - **Tests** (`tests/backend/test_main.py`, 15 new):
    - the English template equals the old text, as a literal;
    - the hi notice is in Devanagari and the te notice in Telugu script,
      each with the name in it once;
    - ta, bn, an unknown code and an empty one give the English text;
    - each template has the `{name}` slot exactly once and no other;
    - through `/match` (degraded, with a fake retriever): the notice in en,
      hi, te, ta and bn, and the same slugs, statuses and checks as the
      English run;
    - the hi and te notices appear in `docs/TRANSLATIONS_REVIEW.md`.
  - **Full suite:** 729 passed, 6 xfailed.
- **Statuses:** **notice text only on the backend; cannot change a
  status.** `scheme_notice()` only builds the `notice` string, after
  matching, post-processing and explain have run, and nothing reads that
  field.
- **Not done:** a native speaker hasn't reviewed the hi and te notice yet
  (`docs/TRANSLATIONS_REVIEW.md`).

## 26. Fact pairing: the relevance check made in code (`backend/app/fact_pairing.py`, behind `FACT_PAIRING`)

- **What** (2026-12-03; uncommitted at the time of writing):
  - **New module `backend/app/fact_pairing.py`.** `main.run_match()` applies
    it between `collect()` and `finalize()`, only when `FACT_PAIRING` is
    exactly "1". It is listed in `main.FEATURE_FLAGS`, so it shows in the
    start-up line and in `/health` (#24).
  - **The rule.** For every result still eligible after `explain()`,
    whether the LLM explained it, the template did, or it ranked past the
    five `explain()` covers:
    - it reads the unverified conditions, the ones "Conditions to check"
      shows (`postprocess.caveats_for`) first;
    - a condition pairs with a field the person gave when it contains one
      of that field's words: land (land, acre, hectare, agricultural land,
      pattadar), income (income, salary, earning), disability (disability,
      PwD, %) and caste category (SC, ST, OBC in capitals; caste in any
      case). Never age;
    - a field a passed check covers is skipped, by the rule path 5's
      validator applies (`generate._CHECKED_KEYS` over `generate._passed`);
    - a result `finalize()` will downgrade anyway (a stricter bound among
      its caveats) is skipped, so it keeps that path's own reason and
      `stricter_limit` row.
  - **What a paired result gets:**
    - status needs_checking;
    - `generate.fallback_reason()`'s needs-checking template as its reason,
      and that template's citation. Without this the card would say "Every
      condition we could check is met";
    - `fact_pair`, in `explain()`'s `relevant_unverified` shape
      (`condition`, `fact`, `fact_field`). The fact is worded by
      `generate._fact_value`, e.g. "land acres: 2".
  - **`main.status_check`** shows `fact_pair` as the row path 5's pair
    gives: `other_condition`, the person's value, the condition. A result
    path 5 already paired is needs_checking before fact pairing runs, so it
    is left alone and never gets a second row.
  - **`scripts/check_match_unchanged.py`** takes `--fact-pairing`. Without
    it, the run sets `FACT_PAIRING=0`. The baseline records the flag.
- **Why:** a scheme's status depended on whether the LLM's answer for it
  validated. Path 5 (`explain()`'s `relevant_unverified`) pairs a fact with
  an unchecked condition only in an answer that passed validation, so a
  scheme whose answer fell back to the template was never paired.
  - **The case:** one cached search, made in Hindi, English and Telugu. In
    Hindi rythu-bima was needs_checking: the model paired "land acres: 2"
    with "The applicant must own some piece of agricultural land under
    his/her name." In English and Telugu both answers failed validation,
    and rythu-bima stayed eligible.
  - **Diagnosed in process, with no LLM call** (scratch copies of the
    caches, every provider call refused). Two rules were measured over all
    cached queries before this was written. This is the second, A2,
    without age: every age pair in the cache was a condition about someone
    else, such as nfbs's "The age of the deceased breadwinner must have
    been more than 18 years and less than 60 years."
- **Evidence:**
  - **Baselines** were saved before any change, from `93d8cc5`, with no
    uncommitted changes under `backend/` or `scripts/`: `UNIT_GUARD` off and
    on × `DOB_AGE` off and on. Each had 110 answered, 20 refused and 0
    invariant breaks.
  - **`FACT_PAIRING` off** (`scripts/check_match_unchanged.py`): see #28.
    The only differences are #28's quoted-clause text.
  - **`FACT_PAIRING` on:** each of the four `UNIT_GUARD` × `DOB_AGE`
    combinations was saved with `--fact-pairing --save` to a scratch file
    outside the repo, and compared with the baseline per query and scheme
    (not per index, since a status change reorders results). The four came
    out the same:
    - **exactly the 7 expected results change, eligible → needs_checking:**
      ysrjk for `cache:4b9f7a90259f`, `cache:855a3fb04bb9`,
      `cache:c012eb79ce94` (hi) and gold_001; rythu-bima for
      `cache:53f462a6af3e` (en) and `cache:5f088c3fa27e` (te); afag for
      gold_012;
    - **each keeps its old rows in order, plus one row:** `other_condition`,
      outcome unknown, decisive, `rule_verbatim` true. `your_value` is "land
      acres: 2" (afag: "land acres: 1.2"), and `rule_text` is the land
      condition: rythu-bima's "The applicant must own some piece of
      agricultural land under his/her name.", afag's "Farmers may be
      required to own agricultural land in the state…", ysrjk's "…Lands
      falling in these villages are not eligible under the scheme…";
    - **each reason is now the needs-checking template** in the search's
      language (en, te, hi), and none says "Every condition we could check
      is met". `matched_clause` is unchanged for ysrjk; for rythu-bima only
      #28's ": " goes; for afag it is now the template's citation (the first
      eligibility clause) in place of the model's;
    - **nothing else changes,** apart from #28's text in sl (gold_062) and
      aasra (gold_096). In 5 queries the downgraded result moves below the
      results still eligible (`finalize()`'s order);
    - **0 of 1,100 invariant breaks** in each run.

    `check_match_unchanged.py --fact-pairing --unit-guard --dob-age`
    against the baseline, with #28's allowed paths: 110 compared, 101
    identical, 9 with allowed differences, and 7 with unexpected ones,
    which are exactly the 7 queries above. It counts 7 `status` paths; the
    other paths are the moved results' fields at their new indices.
  - **Tests** (`tests/backend/test_fact_pairing.py`, 62). Schemes are
    written into the test corpus with the real condition texts of
    rythu-bima, afag, ysrjk and nfbs. The real matcher, post-processing and
    response code run on them; understand, retrieval, explain and the
    question are stubbed:
    - **the 7 cached results** (rythu-bima en and te, afag for gold_012,
      ysrjk for 4 queries), with what `explain()` returned for each
      (template or validated answer): eligible with the flag off; with it
      on, needs_checking, the old rows plus one `other_condition` row last,
      a reason that doesn't claim eligibility, and the other fields the
      same;
    - **nfbs:** the deceased breadwinner's conditions, for six cached
      profiles and for one that gives every field: the response is
      identical with the flag on;
    - **rythu-bima in en, hi and te,** as cached (hi paired by path 5, en
      and te from the template) and two other mixes. With the flag off it
      reproduces the bug (en and te eligible, hi needs_checking). With it
      on, all three are needs_checking, with the same single row;
    - **the words:** each field's words, words that must not count
      ("landholding", "island", "salaried", a lower-case "st"), and no age;
    - **a field a passed check covers** (land, income, SC, PwD) is skipped,
      and the same condition pairs on a scheme that doesn't check it;
    - **a scheme the stricter bound downgrades** keeps its `stricter_limit`
      row, and the response is the same with the flag off;
    - **a property test:** 8 seeds × 25 random profiles over generated
      schemes. `apply()` only moves eligible to needs_checking, never
      changes its inputs, and only pairs a field that was given. After
      `finalize()`, no status moves up or to not_eligible;
    - **the invariant through `/match`:** 4 seeds × 10 random searches with
      the flag on and off. Each changed result has the old rows plus
      `other_condition`, and conftest checks every response;
    - the flag is on only for exactly "1", and is off by default.
  - **`tests/backend/test_flags.py`** now expects three flags in the
    registry, the start-up line and `/health` (17 tests, from 15).
  - **Full suite:** 864 passed, 6 xfailed.
- **Statuses:** **can change a status, only when `FACT_PAIRING=1`;**
  eligible → needs_checking only. With the flag off, `/match` is unchanged
  (the comparisons above). It is off by default; turning it on is the
  owner's decision.
- **Not done:**
  - no dev evaluation with the flag on: the evaluation scripts don't take
    it, and any run would need asking first;
  - the words are English, and match the scheme's conditions, which are
    English, never the person's text. A condition in other words is missed
    ("landholding"), and one the person's value already meets still pairs.
    Either way the scheme can only become needs_checking.

## 27. Identical `/match` requests share one run (`main.py`)

- **What** (2026-12-03; uncommitted at the time of writing):
  - **`match_schemes()`**, the `POST /match` route, is now a wrapper. The
    pipeline moved unchanged into `run_match()`.
  - **`request_key()`** is a sha256 of what the response depends on: the
    stripped query, the language as it runs (an unknown one is "en"), the
    answers (with a clarification), the corrections and `flag_states()`.
  - **The first request** with a key adds an event to `_IN_FLIGHT`, runs
    `run_match()`, and in a `finally` removes the entry and sets the event.
    So a run that raises, a 422 included, releases its waiters too.
    `_IN_FLIGHT` has its own lock.
  - **A repeat** with the same key waits on that event, then calls
    `run_match()` itself. By then understand's, explain's and the question's
    answers are in their caches, so it makes no LLM call. It waits at most
    `SINGLE_FLIGHT_WAIT_S` (120 s, longer than the frontend's 90 s timeout).
    After that it logs a warning and runs on its own.
- **Why:** the duplicate LLM calls found on 2026-12-03 came from the
  frontend's 90 s timeout and its "Try again". The retry sends the identical
  request while the server is still running the first. The server doesn't
  cancel an abandoned request, and nothing made the two share a run. The
  duplicate cache writes were 19 s, 2 min 6 s, 12 s and 1 s apart.
- **Evidence:**
  - **`/match` unchanged:** the comparisons in #28 run through this wrapper.
    Their only differences are #28's quoted-clause text (and, with
    `FACT_PAIRING=1`, #26's).
  - **Tests** (`tests/backend/test_single_flight.py`, 13). `understand()`
    and `explain()` run for real on a thread-safe fake provider that can
    hold a call until the test releases it:
    - **two identical concurrent requests:** exactly one understand call
      and one explain call, and equal responses. Eight do the same;
    - **an exception in the first** (a `RuntimeError` from its LLM call, and
      separately a 422) releases the waiter, which runs normally and
      answers;
    - **different requests** (description, language, clarification,
      correction) finish while the first is held, and never wait;
    - **the bounded wait:** with `SINGLE_FLIGHT_WAIT_S` at 0.2 s, the
      waiter gives up, logs the warning and answers while the first is
      still held;
    - `_IN_FLIGHT` is empty after every test;
    - **`request_key`:** the same for surrounding spaces, an unknown
      language and a blank clarification; different for the description,
      language, answers, clarification, corrections and a flag.
    - Run 15 more times in a row, all passed.
  - **Full suite:** 864 passed, 6 xfailed.
- **Statuses:** **cannot change a status.** A repeat runs the same
  `run_match()` on the same inputs. Waiting only changes when it runs, and
  whether its LLM steps find a cache entry or make the call, which the
  cache makes the same answer.
- **Not done:**
  - the lock is per process, like the caches it relies on. Several uvicorn
    workers would each run their own;
  - a repeat that gives up after 120 s still makes its own calls;
  - the frontend's timeout and its retry are unchanged.

## 28. Quoted clauses without leading punctuation (`main.py`, display only)

- **What** (2026-12-03; uncommitted at the time of writing):
  - **`clean_clause()`** removes leading spaces and `: ; , . - – — ' " “ ” ‘ ’`
    from `matched_clause`. That is the set `postprocess.quotable` strips
    from a caveat (`_LEADING_JUNK`). Brackets and numbering stay ("(a)
    AICTE-approved institutes…"). A clause that is nothing but those
    characters is left as it is.
  - **`clean_reason()`** cleans the clause a code template quotes in a
    reason (`generate.FALLBACK`'s "clause" text, in en, hi and te) the same
    way. Nothing else in a reason changes, including any reason the LLM
    wrote.
- **Why:** the parser split some eligibility texts at an inline
  "Eligibility:" label, so the scheme's first clause starts with ": ". The
  card then showed it, and the template quoted it as “: Farmers in the
  state of…”. In the cache this affected 6 results: aasra, rythu-bima
  twice, sl, sm and uas.
- **Evidence:**
  - **`/match`** (`scripts/check_match_unchanged.py`, `FACT_PAIRING` off,
    against #26's baselines). The allowed paths are `results[0..9].reason`
    and `results[0..9].matched_clause`, all spelled out:

    | `UNIT_GUARD` | `DOB_AGE` | Compared | Identical | Allowed (clause text) | Unexpected | Invariant breaks |
    |---|---|---|---|---|---|---|
    | off | off | 110 | 106 | 4 | 0 | 0 of 1,100 |
    | off | on | 110 | 106 | 4 | 0 | 0 of 1,100 |
    | on | off | 110 | 106 | 4 | 0 | 0 of 1,100 |
    | on | on | 110 | 106 | 4 | 0 | 0 of 1,100 |

    The 4 are the same in every run, each at its `reason` and
    `matched_clause`: rythu-bima for `cache:53f462a6af3e` (en) and
    `cache:5f088c3fa27e` (te), at `results[1]`; sl for gold_062, at
    `results[6]`; aasra for gold_096, at `results[2]`.

    - **4 of the 6 are in the comparison.** sm and uas belong to queries the
      script refuses, because they would need an LLM call.
    - **Only leading characters go.** One more run, with `UNIT_GUARD` and
      `DOB_AGE` on and `FACT_PAIRING` off, was saved to a scratch file and
      compared with the baseline per query and scheme: no status changed,
      nothing moved, and in each of the 4 both `matched_clause` and `reason`
      differ only by one run of leading spaces and punctuation removed (at
      the start, or right after the template's “).
  - **Tests** (`tests/backend/test_clause_cleanup.py`, 58):
    - each character removed and each kept: brackets, "1." numbering,
      punctuation inside the clause, a clause that is only punctuation,
      empty and None;
    - the cleaned clause is always the end of the original;
    - the template's clause in en, hi and te, and a model's reason, a
      template without a clause and an empty one left alone;
    - **through `/match`,** with the scheme's first chunk starting ": "
      and `explain()` giving the template, no entry, or a model answer
      citing that chunk, in en, hi and te: the clause is clean, and is
      still part of the chunk's text and the scheme's eligibility text;
    - against a run with both functions replaced by the identity: the same
      statuses, checks and every other field.
  - **Full suite:** 864 passed, 6 xfailed.
- **Statuses:** **display only; cannot change a status.** Both functions
  run on the finished strings, after `finalize()` and `status_check()`,
  and nothing reads `reason` or `matched_clause`.

## 29. Limits for a public URL (`backend/app/limits.py`, `main.py`)

- **What** (2026-12-04; uncommitted at the time of writing):
  - **`backend/app/limits.py`** (new) holds the limits. `main.match_endpoint()`,
    now the `POST /match` route, runs `match_schemes()` inside them:
    - **per client IP:** `RATE_LIMIT_PER_MINUTE` (5) in any 60 seconds and
      `RATE_LIMIT_PER_DAY` (30) per UTC day; over either, a 429;
    - **at once:** `MAX_CONCURRENT_MATCH` (2) requests worked on; one more
      gets a 503 "busy" at once, and its per-IP count is given back;
    - **for the whole server:** `GLOBAL_DAILY_CAP` (40) new searches per UTC
      day. `main.install_call_gate()` wraps `understand._generate` at import
      (at run time; the file is not edited). Every LLM call of `understand()`,
      `phrase_question()` and `explain()` goes through it. A request's first
      call takes one of the day's slots; when none is left it raises
      `limits.CapReached` instead of calling. That is not an
      `UnderstandError`, so no fallback catches it, and the request ends in a
      429. A request answered entirely from the caches never reaches the
      gate, so it never counts. `0` serves cached answers only. Outside a
      request (the scripts) the gate only passes calls through;
    - **the client IP:** the peer's address. `X-Forwarded-For` is read, its
      last entry only, when the peer is in `TRUSTED_PROXY_IPS`; the server
      runs uvicorn with `--no-proxy-headers` (#30);
    - **refusals:** `{"detail": <message>, "reason": "busy" | "minute" |
      "day" | "cap"}` with `Retry-After`. The message is in en, hi or te by
      the request's `language` (English for ta and bn), and listed in
      docs/TRANSLATIONS_REVIEW.md. The log line says `/match refused:
      <reason>`, never an address or a text;
    - **the counters** are in memory, in one process; a restart resets them.
      Past 10,000 tracked addresses, those idle for a minute are forgotten,
      except for today's day counts.
  - **`/health`** answers `{"status": "ok"}`. The flags and providers (#24)
    go only to a request whose `X-Health-Token` header equals
    `HEALTH_TOKEN`, compared in constant time; with no token set, to no one.
  - **`language`** outside en/hi/te/ta/bn is a 422 (a `MatchRequest`
    validator). It used to run as `en`. A missing `language` is still `en`.
  - **Settings:** every limit, `HEALTH_TOKEN`, `TRUSTED_PROXY_IPS` and
    `SINGLE_FLIGHT_WAIT_S` (a constant, 120, until now) come from the
    environment or `.env`. Blank or unset means the default. A value that
    isn't a whole number, or is below its minimum, is replaced by the default
    with a warning naming the variable, never its value. Start-up logs one `limits:` line: the
    numbers, the number of trusted proxies, and whether a token is set,
    never its value.
  - **`ALLOWED_ORIGINS`:** blank now means the default
    (`http://localhost:8080`), as for every other setting
    (`main.allowed_origins()`). It meant no origin at all, which broke
    `docker compose --profile local` with the sample env file.
  - **CORS** allows GET too, so the page can ask `/health` first.
  - **Frontend** (not under this log's rule, listed for completeness):
    `VITE_REQUEST_TIMEOUT_MS` (120,000 by default; it was a fixed 90 s);
    the start-up wait on `/health`, with "starting up" on the loading screen
    and the updating banner; the four refusals as their own messages, in
    en, hi and te.
- **Why:** PROJECT_STATUS H3 and M1, §3.4 C2–C4, C6 and C8. On free-tier
  keys, a public `/match` could be used up by a handful of people. `/health`
  showed key names and flags to anyone. An unknown language ran silently in
  English. The page gave up at 90 s, while the server's single-flight wait
  is 120 s.
- **Evidence:**
  - **`/match` unchanged** (`scripts/check_match_unchanged.py`, against
    baselines saved at `a14d5d0`, before this change). The script calls
    `match_schemes()`, so it runs the gate installed at import (passing
    through, as outside a request) and every other change in `main.py`;
    the route's limits are covered by the tests below.

    | Flags | Compared | Identical | Differences | Refused (would need an LLM call) | Invariant breaks |
    |---|---|---|---|---|---|
    | all off | 115 | 115 | 0 | 19 | 0 of 1,150 |
    | `UNIT_GUARD`, `DOB_AGE`, `FACT_PAIRING` on | 115 | 115 | 0 | 19 | 0 of 1,150 |

    Both runs were made again at the end, on the final code (with
    `allowed_origins()` and every later change), with the same result in
    each, and `data/cache` unchanged. The baselines were saved with no
    uncommitted change under `backend/` or `scripts/`.
  - **Tests** (`tests/backend/test_limits.py`, 57):
    - the settings (defaults, blanks, a bad or too small value replaced by
      the default with a warning, a trusted-proxy entry that isn't an
      address) and the `limits:` line, which never shows the token;
    - the per-minute window and the UTC day, each with its reset and
      `Retry-After`, with a fake clock; idle addresses forgotten;
    - the daily cap, its reset at UTC midnight, and `0`;
    - the client IP: the header ignored from anyone but the proxy, only its
      last entry used, one that isn't an address ignored, IPv6;
    - the gate: one slot per request however many calls it makes, none for
      a cached answer, never refusing outside a request, installed once;
    - over HTTP: 5 a minute then a 429 with the reason and the message in
      en, hi and te; the day limit; busy with two threads held inside the
      pipeline, and the busy request's count given back; a slot freed when
      the pipeline fails; a 422 not counted; the global cap through the
      real pipeline with a fake provider, across a UTC day; the response
      under the limits identical to the one without them;
    - `/health` with no token, a wrong one and the right one; the browser's
      GET allowed by CORS; `ALLOWED_ORIGINS` blank, spaced, with a slash,
      with a wildcard;
    - every message listed in docs/TRANSLATIONS_REVIEW.md.

    Changed: `test_main.py` (an unknown language is a 422, in four
    spellings; every listed language accepted), `test_flags.py` (`/health`
    with the token), `test_single_flight.py` (no unknown language),
    `tests/conftest.py` (generous limits for every other test).
  - **Frontend tests:** `src/lib/api-server.test.ts` (14: the timeout
    setting, each refusal kind, a 503 without a reason, the start-up wait
    with fake timers, giving up after the timeout, asking again after a
    network failure, mock mode); `i18n-screens.test.tsx` (the four
    refusals and "starting up" in hi and te); `api-corrections.test.ts`
    (`/health` asked first).
  - **Full suites:** `python -m pytest` 966 passed, 6 xfailed; `npm test`
    305 passed; `npm run typecheck` clean.
- **API contract:** **changes.** An unknown `language` is a 422; `/health`
  without the token is `{"status": "ok"}` only; `/match` can answer 429 or
  503. A client sending en, hi, te, ta or bn within the limits sees no
  difference.
- **Statuses:** **cannot change a status.** A request the limits let
  through runs the same code on the same input; the gate only counts. A
  refused request gets no results at all, never different ones.

## 30. The deployment: image, data archive, demo cache, clean-up (`scripts/`, `backend/Dockerfile`)

- **What** (2026-12-04; uncommitted at the time of writing). Nothing here
  runs in the API's request path.
  - **`scripts/make_data_archive.py`** (new) writes
    `yojanamitra-data-<YYYYMMDD>-<sha12>.tar.gz` and its `.sha256`, by
    default to `~/yojanamitra-archives/` (it refuses a folder inside the
    repo). It holds `data/interim`, `data/index` and the demo cache, with no
    `.DS_Store` or `._*` file. The tarball is byte for byte the same for the
    same data (sorted entries, fixed times, owners and modes, gzip time 0).
    Before keeping it, it checks every entry and that the cache in it is
    only the demo cache. It uploads nothing, and prints the `scp` and
    `sha256sum -c` commands and a gold id for the smoke test.
  - **`scripts/demo_cache.py`** (new) decides the demo cache. From
    `understand.jsonl`: the understand-v4.1 entries whose (text, language)
    is exactly a gold row's (description stripped, as `/match` reads it),
    and the follow-up questions' wording (phrase-understand-v4.1, text
    `field:<name>`). From `generate.jsonl`: the entries whose key the gold
    queries compute. Those keys are found by running every gold query
    through `match_schemes()`, with `UNIT_GUARD`, `DOB_AGE` and
    `FACT_PAIRING` all off and then all on, recording each
    `generate.cache_key`. The `.env` is not loaded, every LLM call raises
    instead, and the app reads copies of the caches in a temporary folder,
    which are checked unchanged afterwards. It runs gold queries of every
    split; nothing is scored.
  - **`scripts/data_archive.py`** (new): the archive's layout, hashes, and
    a checked extraction. It refuses absolute paths, `..`, links, and
    anything outside `interim/`, `index/` and the three cache files, and
    extracts with `filter="data"`.
  - **`scripts/restore_data_backup.py`** gains `--archive FILE`: it checks
    the `.sha256` file and every entry, unpacks, moves an existing folder
    aside (never deletes it), and rebuilds and checks `chunks.jsonl` as
    before. It doesn't need `huggingface_hub`.
  - **`scripts/purge_cache.py`** (new) deletes cache entries whose
    `meta.created` is older than N days (7 by default), or missing, or
    unreadable. It keeps the demo cache's keys and the follow-up questions'
    wording, rewrites each file atomically, and prints counts only. It
    refuses a cache folder without `demo_keys.json` unless given
    `--no-demo-keys`, so it can't be pointed at `data/cache` by mistake.
  - **`scripts/container_entrypoint.py`** (new), the container's start:
    1. check and unpack the archive, unless the one already unpacked has
       the same SHA-256; add the demo cache to the cache volume;
    2. rebuild `chunks.jsonl` if it is missing or stale, and check it
       against `data/index/manifest.json`;
    3. purge the cache (`CACHE_MAX_AGE_DAYS`);
    4. `exec` uvicorn with one worker, `--no-proxy-headers` and
       `--no-server-header`.

    Any mismatch prints one line, `entrypoint: refusing to start: …`, and
    exits 1.
  - **`backend/Dockerfile`** (new): python:3.13-slim, torch 2.14.0 from the
    CPU index (checked to be the `+cpu` build), the pinned requirements,
    and bge-m3 at revision `5617a9f6…` with only the 10 files it loads,
    made readable to the app's user in the download's own layer, and
    checked to load offline as that user. It runs as uid 1000, has a
    HEALTHCHECK, and `/app/data/cache` is a volume. `.dockerignore` lets in
    only `backend/requirements.txt`, `backend/app/` and `scripts/` (not
    `scripts/classifier/`).
  - **Outside `backend/` and `scripts/`:** `docker-compose.yml` (the
    backend on 127.0.0.1:8000, plus Caddy on 80 and 443 for the VM, or the
    Vite dev server locally), `deploy/Caddyfile`,
    `deploy/backend.env.example`, `DEPLOY.md`, and README sections
    "Deployment", "Limits" and "Privacy".
- **Why:** PROJECT_STATUS H1 (a single archive), H3 (deploy), M1 and §3.4
  C5 (what the server keeps, and for how long) and C11 (the cold start).
  The owner chose an Oracle Cloud Always Free VM. The archive is copied
  over SSH with no token on the server. The demo cache is made of gold-set
  texts only, never what anyone typed into the app. Older entries are
  purged at start and by a daily restart.
- **Evidence:**
  - **The demo cache's recomputation** (no LLM call, no write to
    `data/cache`; its SHA-256 was the same before and after): 104 gold
    rows, 102 with a cached understanding. With the flags off, 83 were
    answered from the cache and 19 refused (they would need an LLM call),
    and the same with all three on. 98 explanation keys were found in the
    cache.
  - **A trial archive** of this checkout (83 MB, in a scratch folder, not
    kept): 102 gold understandings, 13 follow-up questions, 98
    explanations, built in about 50 s. `container_entrypoint.start()` on
    it into an empty scratch `data/` folder: unpacked (213 demo cache
    entries), `chunks.jsonl` rebuilt and matching the manifest, the purge
    kept all 115 + 98 entries. A second start skipped the unpacking.
    Built again by `make_data_archive.py` as the owner will run it (3 min
    36 s, recomputing the demo cache): the same SHA-256, `cc2e6c8263a8…`,
    and `gold_001` named for the smoke test (83 gold rows answered with no
    LLM call, flags off and on). `data/cache` was unchanged.
  - **The image,** built for linux/arm64 on this Mac (Docker Desktop; about
    19 minutes the first time, mostly the bge-m3 download): 5.7 GB
    (`docker image inspect`: 5,701,200,617 bytes). Its largest layers are
    bge-m3 2.29 GB, CPU torch 808 MB and the pinned requirements 645 MB.
    Every pinned wheel installed on aarch64. The build checked that torch is
    `2.14.0+cpu` and that bge-m3 loads offline as the app's user. The first
    build logged huggingface_hub's `trees/` file as unreadable to that user
    (a warning, not a failure). The download step now makes every file
    readable, the load check asserts it, and the rebuild passed with no
    warning.
  - **The container, started from that archive** with all three flags on,
    a health token and no LLM key. Only `/health` was called, plus one
    `/match` with `language: "fr"`, refused with 422 before anything ran.
    It unpacked and checked as above, logged `flags: UNIT_GUARD=on
    DOB_AGE=on FACT_PAIRING=on` and the `limits:` line, and was ready in
    about 40 s, using 2.45 GiB. `/health` gave `{"status":"ok"}` without
    the token and the flags with it; Docker's healthcheck said healthy; it
    ran as uid 1000. A restart skipped the unpacking (ready in 15 s). With
    a damaged `.sha256` file it printed `entrypoint: refusing to start: …
    does not match its .sha256 file …` and exited 1. The test container and
    its volume were removed.
  - **Tests** (`tests/backend/test_deploy_scripts.py`, 37; no network, no
    LLM, nothing under `data/`):
    - the purge: old, missing and unreadable dates removed, the demo keys
      and the question wording kept, the dry run, the refusal without
      `demo_keys.json`;
    - the demo filter: gold texts exactly (a reply added is left out), the
      phrase entries, only the keys given;
    - the archive: its contents, no macOS files, byte-identical twice, the
      refusal of an output folder in the repo, the check that refuses a
      non-gold entry;
    - the extraction: an absolute path, `..`, a link and an unknown file
      each refused; a wrong `.sha256` refused;
    - `restore_data_backup.py --archive`: restores, moves the old folder
      aside, rebuilds `chunks.jsonl`, and refuses a bad hash;
    - the entrypoint: starts from an archive, skips the unpacking when
      unchanged, rebuilds stale chunks, and refuses a wrong hash, a chunks
      mismatch, zero or two archives, and a bad `PORT` or
      `CACHE_MAX_AGE_DAYS`.
  - **Full suite:** 966 passed, 6 xfailed.
- **Statuses:** **cannot change a status.** These scripts run outside the
  API's request path. The server's data is the same `interim/` and
  `index/`, checked by hash and against the manifest, and its cache holds
  only entries the gold queries themselves produced, which `/match`
  returns unchanged (#29's comparison). The purge only removes cache
  entries; a removed one is computed again, at the cost of quota.

## Known gaps

- **#5 is untested on dev.** Its only positive evidence is one hand-made
  query.
- **The frozen understand-v4.1 drops an age stated without a first-person
  word** ("I am a farmer in Telangana, 60 years old"). So the most natural
  age-60 query never reaches rule (d): the scheme is needs_checking from the
  matcher because age is unknown.
- **rythu-bima's source text states both 18-59 (three times) and 18-60
  (twice).** The typed constraint took 18-60. The downgrade in #5 relies on
  the other one.
- **Dev evidence overall is 20 rows,** and several decisions above rest on a
  single row or on a query written for the purpose.
