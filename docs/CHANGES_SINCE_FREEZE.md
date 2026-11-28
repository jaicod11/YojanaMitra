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
  retrieved, only when the person submits one.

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
  - #16 adds the person's corrections.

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
