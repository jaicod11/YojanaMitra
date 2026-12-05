// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import {
  ApiError,
  fetchMatches,
  setServerStartingUp,
  toMatchResponse,
  type ApiErrorKind,
} from "@/lib/api";
import { cancelDictation } from "@/lib/dictation";
import {
  LANGUAGE_NAMES,
  MESSAGES,
  setUiLanguage,
  translate,
  type Locale,
  type MessageKey,
} from "@/lib/i18n";
import incomeTable from "@/lib/income-basis.json";
import { stopReading } from "@/lib/read-aloud";
import type { MatchResponse } from "@/lib/scheme-matches";
import { Route as IndexRoute } from "@/routes/index";
import { Route as RootRoute } from "@/routes/__root";
import {
  FakeRecognition,
  fakeVoice,
  installRecognition,
  installSynthesis,
  removeRecognition,
  removeSynthesis,
} from "@/test/fake-speech";

// The whole page in Hindi and Telugu, with /match answered by fixtures: no
// network. The scan below fails on any English UI text left on a screen.

// The shell's 404 and error screens link home through the router; a plain
// link stands in for it here.
vi.mock("@tanstack/react-router", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@tanstack/react-router")>();
  return {
    ...actual,
    Link: ({
      to,
      children,
      className,
    }: {
      to: string;
      children: ReactNode;
      className?: string;
    }) => (
      <a href={to} className={className}>
        {children}
      </a>
    ),
    useRouter: () => ({ invalidate: () => {} }),
  };
});

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, fetchMatches: vi.fn() };
});
const fetchMock = vi.mocked(fetchMatches);

const Index = IndexRoute.options.component!;

beforeAll(() => {
  // What Radix's select needs and jsdom lacks.
  Element.prototype.scrollIntoView ??= () => {};
  Element.prototype.hasPointerCapture ??= () => false;
  Element.prototype.releasePointerCapture ??= () => {};
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver;
});
beforeEach(() => fetchMock.mockReset());
afterEach(() => {
  cleanup();
  cancelDictation();
  stopReading();
  removeRecognition();
  removeSynthesis();
  act(() => setUiLanguage("en"));
  document.documentElement.lang = "en";
});

function renderPage() {
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <Index />
    </QueryClientProvider>,
  );
}

// ---------------------------------------------------------------------------
// The scan
// ---------------------------------------------------------------------------

/**
 * English UI text that a Hindi or Telugu screen must never show: every
 * English message, split at its placeholders, keeping the pieces that have a
 * letter and at least 3 characters. A piece that a Hindi or Telugu message
 * also contains on purpose ("(myScheme)", "VITE_API_BASE_URL") is not a sign
 * of a leak, so it is left out.
 */
function englishPieces(): string[] {
  const translated = [...Object.values(MESSAGES.hi), ...Object.values(MESSAGES.te)];
  const pieces = new Set<string>();
  for (const value of Object.values(MESSAGES.en)) {
    for (const raw of value.split(/\{\w+\}/)) {
      const piece = raw.trim();
      if (
        piece.length >= 3 &&
        /[A-Za-z]/.test(piece) &&
        !translated.some((text) => text.includes(piece))
      )
        pieces.add(piece);
    }
  }
  return [...pieces];
}
const PIECES = englishPieces();

/**
 * The English UI text on a screen shown in `locale`: in its text, and in its
 * aria-label, title, placeholder and alt attributes. Anything marked with a
 * different language is skipped, because it is meant to be as it is: scheme
 * names and the scheme's own text (lang="en"), the person's own words and the
 * API's reasons (the search's language), each language's own name in the
 * selector.
 */
function englishOn(root: Element, locale: Locale): string[] {
  const copy = root.cloneNode(true) as Element;
  for (const el of [...copy.querySelectorAll("[lang]")])
    if (el.getAttribute("lang") !== locale) el.remove();
  const found: string[] = [];
  const check = (text: string | null, where: string) => {
    if (!text) return;
    for (const piece of PIECES)
      if (text.includes(piece)) found.push(`${where}: "${piece}" in "${text.trim()}"`);
  };
  const walker = document.createTreeWalker(copy, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode())
    check(node.textContent, "text");
  for (const el of [copy, ...copy.querySelectorAll("*")])
    for (const attr of ["aria-label", "title", "placeholder", "alt"])
      check(el.getAttribute(attr), attr);
  return found;
}

const latinWords = (text: string) => text.match(/[A-Za-z][A-Za-z'’]*/g) ?? [];

/**
 * A stricter scan: in text shown in `locale`, every word in Latin letters
 * must be one the Hindi or Telugu messages use on purpose (BPL, SC, ITI,
 * myScheme, YojanaMitra, ...) or come from the API's data in the fixtures
 * (a state, an occupation, a scheme name inside the notice). It catches
 * English that is not a whole message: a part of one, or a new string.
 */
function latinOn(root: Element, locale: Locale): string[] {
  const allowed = new Set([
    ...latinWords(Object.values(MESSAGES[locale]).join(" ")),
    ...(["en", "hi", "te"] as const).flatMap((l) => latinWords(JSON.stringify(payload(l)))),
    ...latinWords(QUERY),
  ]);
  const copy = root.cloneNode(true) as Element;
  for (const el of [...copy.querySelectorAll("[lang]")])
    if (el.getAttribute("lang") !== locale) el.remove();
  const texts = [copy.textContent ?? ""];
  for (const el of [copy, ...copy.querySelectorAll("*")])
    for (const attr of ["aria-label", "title", "placeholder", "alt"])
      texts.push(el.getAttribute(attr) ?? "");
  return [...new Set(texts.flatMap(latinWords).filter((word) => !allowed.has(word)))];
}

/** The scan of the page, including Radix's portals and the title. */
function expectNoEnglish(locale: Locale) {
  expect(englishOn(document.body, locale)).toEqual([]);
  expect(latinOn(document.body, locale)).toEqual([]);
  expect(
    englishOn(document.head.querySelector("title") ?? document.createElement("title"), locale),
  ).toEqual([]);
  // Latin digits only, in every language.
  expect(document.body.textContent).not.toMatch(/[०-९౦-౯]/);
}

// ---------------------------------------------------------------------------
// Fixtures: the API's shape, through the real adapter
// ---------------------------------------------------------------------------

const QUERY = "my situation";

function payload(locale: Locale) {
  const words = {
    en: {
      reason: "Your land and work fit this scheme.",
      q: "What is your family's yearly income?",
      ev: "I farm",
    },
    hi: {
      reason: "आपकी ज़मीन और काम इस योजना से मेल खाते हैं।",
      q: "आपके परिवार की सालाना आमदनी कितनी है?",
      ev: "मैं खेती करता हूँ",
    },
    te: {
      reason: "మీ భూమి, పని ఈ పథకానికి సరిపోతాయి.",
      q: "మీ కుటుంబ సంవత్సర ఆదాయం ఎంత?",
      ev: "నేను వ్యవసాయం చేస్తాను",
    },
  }[locale];
  const check = (
    field: string,
    outcome: string,
    your_value: unknown,
    rule_text: string | null,
    extra = {},
  ) => ({
    field,
    outcome,
    your_value,
    rule_text,
    rule_verbatim: true,
    decisive: true,
    ...extra,
  });
  const scheme = (slug: string, status: string, extra: Record<string, unknown>) => ({
    slug,
    scheme_name: `Scheme ${slug}`,
    level: "central",
    status,
    reason: words.reason,
    matched_clause: "The applicant must be a farmer.",
    unverified_conditions: [],
    unverified_verbatim: [],
    caveats: [],
    caveats_verbatim: [],
    requires_dependent_note: false,
    documents: [],
    apply_url: null,
    last_updated: null,
    source_url: null,
    checks: [],
    ...extra,
  });
  return {
    profile_confidence: [
      {
        field: "occupation",
        value: "farmer",
        confidence: "high",
        evidence: words.ev,
        source: "extracted",
      },
      {
        field: "state",
        value: "Telangana",
        confidence: "high",
        evidence: "Telangana",
        source: "extracted",
      },
      { field: "age", value: 39, confidence: "high", evidence: "11/11/1987", source: "derived" },
      {
        field: "annual_income_inr",
        value: 150000,
        confidence: "medium",
        evidence: null,
        source: "corrected",
      },
      { field: "gender", value: null, confidence: null, evidence: null, source: "corrected" },
      {
        field: "land_acres",
        value: 2.5,
        confidence: "high",
        evidence: words.ev,
        source: "extracted",
      },
      {
        field: "caste_category",
        value: "SC",
        confidence: "high",
        evidence: null,
        source: "extracted",
      },
      {
        field: "education_class",
        value: 10,
        confidence: "high",
        evidence: null,
        source: "extracted",
      },
      {
        field: "education_stage",
        value: "school",
        confidence: "high",
        evidence: null,
        source: "extracted",
      },
      {
        field: "residence",
        value: "rural",
        confidence: "high",
        evidence: null,
        source: "extracted",
      },
      {
        field: "marital_status",
        value: "widowed",
        confidence: "high",
        evidence: null,
        source: "extracted",
      },
      {
        field: "is_minority",
        value: false,
        confidence: "high",
        evidence: null,
        source: "extracted",
      },
      {
        field: "bpl_household",
        value: true,
        confidence: "high",
        evidence: null,
        source: "extracted",
      },
      {
        field: "family",
        value: "widow_with_children",
        confidence: "high",
        evidence: null,
        source: "extracted",
      },
      {
        field: "prior_benefit_schemes",
        value: ["PM Kisan"],
        confidence: "high",
        evidence: null,
        source: "extracted",
      },
      {
        field: "applying_for",
        value: "child",
        confidence: "high",
        evidence: null,
        source: "extracted",
      },
    ],
    clarifying_question: words.q,
    clarifying_field: "annual_income_inr",
    notice: `Golden Harvest Yojana: ${words.reason}`,
    results: [
      scheme("eligible-one", "eligible", {
        caveats: ["The farmer should have a bank account."],
        caveats_verbatim: [false],
        unverified_conditions: [
          "The farmer should have a bank account.",
          "Must live in the village.",
        ],
        unverified_verbatim: [false, true],
        requires_dependent_note: true,
        documents: ["Aadhaar Card", "Land records"],
        apply_url: "https://www.myscheme.gov.in/schemes/eligible-one",
        last_updated: "2024-03-28",
        checks: [
          check("occupation", "pass", "farmer", "Must be a farmer."),
          check("land", "pass", 2.5, null),
          check("income", "pass", 150000, "Income under Rs. 2,00,000.", { rule_verbatim: false }),
          check("age", "pass", 39, "Aged 18 to 60."),
          check(
            "category",
            "pass",
            { caste_category: "SC", is_minority: false, disability_percent: 45 },
            null,
            {
              decisive: false,
            },
          ),
          check("education_class", "pass", 10, null),
          check("bpl_household", "pass", true, null),
          check("not_availing_other_scheme", "pass", null, null),
        ],
      }),
      scheme("needs-one", "needs_checking", {
        level: "state",
        checks: [
          check("residence", "unknown", "rural", null),
          check("stricter_limit", "unknown", 150000, "Income under Rs. 1,00,000."),
          check("other_condition", "unknown", null, null),
          check("no_checkable_rules", "unknown", null, null),
          check("nothing_about_you", "unknown", null, null),
          check("registration_gate", "unknown", null, null),
        ],
      }),
      scheme("not-one", "not_eligible", {
        level: null,
        checks: [
          check("land", "fail", 1, "At least 2 acres."),
          check("age", "fail", 1, "Aged 18 to 60."),
          check("marital_status", "fail", "widowed", "Must be married."),
        ],
      }),
    ],
  };
}
const response = (locale: Locale): MatchResponse => toMatchResponse(payload(locale));

// ---------------------------------------------------------------------------
// Driving the page
// ---------------------------------------------------------------------------

/** The header's language selector (the panel has a select of its own). */
function languageTrigger(): HTMLElement {
  return document.querySelector<HTMLElement>('button[role="combobox"]')!;
}

function chooseLanguage(locale: Locale) {
  const trigger = languageTrigger();
  fireEvent.keyDown(trigger, { key: "Enter" });
  fireEvent.click(screen.getByRole("option", { name: LANGUAGE_NAMES[locale] }));
}

const tr = (locale: Locale, key: MessageKey) => MESSAGES[locale][key];

function search(locale: Locale) {
  fireEvent.change(screen.getByRole("textbox"), { target: { value: QUERY } });
  fireEvent.click(screen.getByRole("button", { name: new RegExp(tr(locale, "input.submit")) }));
}

async function showResults(locale: Locale, result: MatchResponse = response(locale)) {
  fetchMock.mockResolvedValueOnce(result);
  search(locale);
  await screen.findByText(tr(locale, "results.heading"));
}

function openEveryAccordion() {
  for (const trigger of screen.getAllByRole("button", { expanded: false }))
    if (trigger.closest("[data-orientation]")) fireEvent.click(trigger);
}

// ---------------------------------------------------------------------------

describe.each(["hi", "te"] as const)("every screen in %s has no English UI text", (locale) => {
  beforeEach(() => act(() => setUiLanguage(locale)));

  it("the input screen", () => {
    renderPage();
    expect(screen.getByText(tr(locale, "input.heading"))).toBeTruthy();
    expectNoEnglish(locale);
  });

  it("the loading screen", async () => {
    renderPage();
    fetchMock.mockReturnValueOnce(new Promise(() => {}));
    search(locale);
    await screen.findByText(tr(locale, "loading.heading"));
    expectNoEnglish(locale);
  });

  it("the loading screen while the server is starting up", async () => {
    renderPage();
    fetchMock.mockReturnValueOnce(new Promise(() => {}));
    act(() => setServerStartingUp(true));
    try {
      search(locale);
      await screen.findByText(tr(locale, "loading.startingUp"));
      expectNoEnglish(locale);
    } finally {
      act(() => setServerStartingUp(false));
    }
    expect(screen.queryByText(tr(locale, "loading.startingUp"))).toBeNull();
  });

  it.each<[ApiErrorKind, number | null, string | null]>([
    ["network", null, null],
    ["timeout", null, null],
    ["http", 503, "Service Unavailable"],
    ["response", 200, null],
    ["config", null, null],
    ["busy", 503, null],
    ["rateMinute", 429, null],
    ["rateDay", 429, null],
    ["dailyCap", 429, null],
  ])("the %s error screen", async (kind, status, detail) => {
    renderPage();
    fetchMock.mockRejectedValueOnce(
      new ApiError(kind, "English message for the logs", status, detail),
    );
    search(locale);
    await screen.findByText(tr(locale, `error.${kind}.title`));
    expect(screen.queryByText("English message for the logs")).toBeNull();
    if (detail) expect(screen.getByText(detail).getAttribute("lang")).toBe("en");
    expectNoEnglish(locale);
  });

  it("the results screen: header, counts, notice, question, panel and every part of every card", async () => {
    renderPage();
    await showResults(locale);
    openEveryAccordion();
    // Everything is there before it is scanned.
    expect(screen.getByText(tr(locale, "income.legend"))).toBeTruthy();
    expect(screen.getAllByText(tr(locale, "check.no_checkable_rules")).length).toBe(1);
    expect(screen.getByText(tr(locale, "card.documents"))).toBeTruthy();
    expect(document.body.textContent).toContain(
      translate(locale, "card.date", { date: "28" }).split("28")[0]!,
    );
    expect(document.body.textContent).toContain("₹1,50,000");
    expectNoEnglish(locale);
  });

  it("marks what is never translated with its own language", async () => {
    renderPage();
    await showResults(locale);
    openEveryAccordion();
    expect(screen.getByText("Scheme eligible-one").getAttribute("lang")).toBe("en");
    expect(screen.getByText("Aadhaar Card").closest("[lang]")?.getAttribute("lang")).toBe("en");
    expect(
      screen
        .getAllByText("“The applicant must be a farmer.”")[0]!
        .closest("[lang]")
        ?.getAttribute("lang"),
    ).toBe("en");
    expect(screen.getByText("“Must be a farmer.”").getAttribute("lang")).toBe("en");
    // The person's own words and the API's reason: the search's language.
    const words = response(locale).profile_confidence[0]!.evidence!;
    expect(screen.getAllByText(words)[0]!.getAttribute("lang")).toBe(locale);
    expect(screen.getAllByText(response(locale).results[0]!.reason)[0]!.getAttribute("lang")).toBe(
      locale,
    );
    expect(screen.getByText(response(locale).notice!).getAttribute("lang")).toBe(locale);
  });

  it("the panel while editing: editor, validation message, pending changes and adding a detail", async () => {
    renderPage();
    await showResults(locale);
    const label = translate(locale, "field.age");
    fireEvent.click(
      screen.getByRole("button", { name: translate(locale, "row.editAria", { label }) }),
    );
    fireEvent.change(screen.getByRole("spinbutton", { name: label }), { target: { value: "500" } });
    fireEvent.click(
      screen.getByRole("button", { name: translate(locale, "editor.doneAria", { label }) }),
    );
    expect(screen.getByRole("alert").textContent).toBe(
      translate(locale, "validate.range", { min: 1, max: 119 }),
    );
    expectNoEnglish(locale);

    fireEvent.click(
      screen.getByRole("button", { name: translate(locale, "editor.cancelAria", { label }) }),
    );
    const work = translate(locale, "field.occupation");
    fireEvent.click(
      screen.getByRole("button", { name: translate(locale, "row.removeAria", { label: work }) }),
    );
    expect(screen.getByText(tr(locale, "mark.willRemove"))).toBeTruthy();
    expect(screen.getByText(translate(locale, "panel.changes.one", { n: 1 }))).toBeTruthy();
    fireEvent.change(screen.getByRole("combobox", { name: tr(locale, "panel.addChooseAria") }), {
      target: { value: "disability_percent" },
    });
    fireEvent.click(screen.getByRole("button", { name: tr(locale, "panel.addAria") }));
    expect(
      screen.getByRole("spinbutton", { name: translate(locale, "field.disability_percent") }),
    ).toBeTruthy();
    expectNoEnglish(locale);
  });

  it("the banner when an update fails, and the screen with no schemes", async () => {
    renderPage();
    await showResults(locale);
    fetchMock.mockRejectedValueOnce(new ApiError("http", "x", 500, "Internal Server Error"));
    const box = screen.getAllByRole("textbox").find((el) => el.tagName === "TEXTAREA")!;
    fireEvent.change(box, { target: { value: "150000" } });
    fireEvent.click(screen.getByRole("button", { name: tr(locale, "clarify.sendAria") }));
    await screen.findByText(tr(locale, "error.staleResults"));
    expectNoEnglish(locale);
    cleanup();

    renderPage();
    await showResults(locale, {
      ...response(locale),
      results: [],
      notice: null,
      clarifying_question: null,
    });
    expect(screen.getByText(tr(locale, "results.none.title"))).toBeTruthy();
    expectNoEnglish(locale);
  });

  it("voice input and Listen: the microphone, what it says while listening, its errors, the number hint and Listen", async () => {
    installRecognition();
    installSynthesis([fakeVoice(`${locale}-IN`), fakeVoice("en-IN")]);
    const said = {
      hi: { interim: "मैं खेती", words: "डेढ़ लाख" },
      te: { interim: "నేను వ్యవసాయం", words: "లక్షన్నర" },
    }[locale];
    renderPage();
    // The input screen: idle, listening with interim words, then an error.
    expect(screen.getByRole("button", { name: tr(locale, "speech.start") })).toBeTruthy();
    expect(screen.getByText(tr(locale, "speech.privacy"))).toBeTruthy();
    expectNoEnglish(locale);
    fireEvent.click(screen.getByRole("button", { name: tr(locale, "speech.start") }));
    act(() => FakeRecognition.last().result([[said.interim, false]]));
    expect(screen.getByText(tr(locale, "speech.listening"))).toBeTruthy();
    expectNoEnglish(locale);
    act(() => {
      FakeRecognition.last().error("not-allowed");
      FakeRecognition.last().end();
    });
    expect(screen.getByRole("alert").textContent).toBe(tr(locale, "speech.error.permission"));
    expectNoEnglish(locale);

    // The results: a card being read, and the follow-up box with the hint.
    await showResults(locale);
    fireEvent.click(screen.getAllByRole("button", { name: tr(locale, "listen.startAria") })[0]!);
    expect(screen.getByRole("button", { name: tr(locale, "listen.stopAria") })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: tr(locale, "speech.start") }));
    act(() => FakeRecognition.last().result([[said.words, true]]));
    expect(screen.getByText(tr(locale, "speech.numberHint"))).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: tr(locale, "speech.stop") }));
    act(() => FakeRecognition.last().end());
    expect(screen.getByText(tr(locale, "speech.stopped"))).toBeTruthy();
    expectNoEnglish(locale);
  });

  it("the app shell's 404 and error screens", () => {
    const NotFound = RootRoute.options.notFoundComponent!;
    const ErrorScreen = RootRoute.options.errorComponent! as (props: {
      error: Error;
      reset: () => void;
    }) => ReactNode;
    render(<NotFound data={undefined} isNotFound routeId="__root__" />);
    expect(screen.getByText(tr(locale, "root.notFound.title"))).toBeTruthy();
    expectNoEnglish(locale);
    cleanup();
    vi.spyOn(console, "error").mockImplementation(() => {});
    render(<ErrorScreen error={new Error("boom")} reset={() => {}} />);
    expect(screen.getByText(tr(locale, "root.error.title"))).toBeTruthy();
    expectNoEnglish(locale);
    vi.mocked(console.error).mockRestore();
  });

  it("the scan itself finds English text and an English aria-label", () => {
    render(
      <div>
        <p>{MESSAGES.en["input.submit"]}</p>
        <button aria-label={MESSAGES.en["clarify.skipAria"]}>
          {MESSAGES[locale]["clarify.skip"]}
        </button>
        <p>{translate("en", "results.found", { n: 4 })}</p>
        <p lang="en">{MESSAGES.en["card.rule"]} (a quote, so skipped)</p>
      </div>,
    );
    const found = englishOn(document.body, locale);
    expect(found).toEqual(
      expect.arrayContaining([
        `text: "Find schemes" in "Find schemes"`,
        `text: "potential matches found" in "4 potential matches found"`,
        `aria-label: "Skip, and stop asking questions" in "Skip, and stop asking questions"`,
      ]),
    );
    // The quote marked lang="en" was skipped.
    expect(found.join(" ")).not.toContain("exact eligibility rule");
    // The stricter scan also finds English that is not a whole message.
    cleanup();
    render(<p>{MESSAGES[locale]["clarify.skip"]} Eligibility is based</p>);
    expect(englishOn(document.body, locale)).toEqual([]);
    // ("is" is allowed: the fixtures' API text has it.)
    expect(latinOn(document.body, locale)).toEqual(["Eligibility", "based"]);
  });
});

it("the scan finds every English screen as English (it has teeth)", () => {
  renderPage();
  expect(englishOn(document.body, "hi").length).toBeGreaterThan(5);
});

describe("the language selector", () => {
  it("switches the UI at once and keeps <html lang> and the title in step", () => {
    renderPage();
    expect(document.documentElement.lang).toBe("en");
    for (const locale of ["hi", "te", "en"] as const) {
      chooseLanguage(locale);
      expect(document.documentElement.lang).toBe(locale);
      expect(document.title).toBe(tr(locale, "page.title"));
      expect(screen.getByText(tr(locale, "input.heading"))).toBeTruthy();
      expect(languageTrigger().textContent).toContain(LANGUAGE_NAMES[locale]);
    }
  });

  it("names each language in its own script", () => {
    renderPage();
    fireEvent.keyDown(languageTrigger(), { key: "Enter" });
    for (const locale of ["en", "hi", "te"] as const) {
      const option = screen.getByRole("option", { name: LANGUAGE_NAMES[locale] });
      expect(within(option).getByText(LANGUAGE_NAMES[locale]).getAttribute("lang")).toBe(locale);
    }
  });
});

describe("results keep the language they were searched in", () => {
  it("shows 'Search again' only when the UI and results languages differ, and re-sends the same search in the new one", async () => {
    renderPage();
    await showResults("en");
    expect(fetchMock).toHaveBeenLastCalledWith(QUERY, "English", undefined, undefined);
    expect(screen.queryByText(tr("en", "results.searchAgain.button"))).toBeNull();

    chooseLanguage("hi");
    // Labels switch; the results don't.
    expect(screen.getByText(tr("hi", "results.heading"))).toBeTruthy();
    expect(screen.getAllByText(response("en").results[0]!.reason)[0]!.getAttribute("lang")).toBe(
      "en",
    );
    expect(
      screen.getByText(
        translate("hi", "results.searchAgain", { language: tr("hi", "language.hi") }),
      ),
    ).toBeTruthy();

    // Back to the results' language: the line goes.
    chooseLanguage("en");
    expect(screen.queryByText(tr("en", "results.searchAgain.button"))).toBeNull();

    chooseLanguage("te");
    fetchMock.mockResolvedValueOnce(response("te"));
    fireEvent.click(screen.getByRole("button", { name: tr("te", "results.searchAgain.button") }));
    // The mutation calls fetchMatches a microtask after the click.
    await waitFor(() =>
      expect(fetchMock).toHaveBeenLastCalledWith(QUERY, "Telugu", undefined, undefined),
    );
    await waitFor(() =>
      expect(screen.queryByText(tr("te", "results.searchAgain.button"))).toBeNull(),
    );
    expect(screen.getAllByText(response("te").results[0]!.reason)[0]!.getAttribute("lang")).toBe(
      "te",
    );
  });

  it("follow-ups keep the original search's language, and the income buttons send its exact words", async () => {
    renderPage();
    chooseLanguage("hi");
    await showResults("hi");
    // The person switches the UI to Telugu but keeps these Hindi results.
    chooseLanguage("te");
    fireEvent.click(screen.getByRole("button", { name: incomeTable.languages.te.family.label }));
    const box = screen
      .getAllByRole("textbox")
      .find((el) => el.tagName === "TEXTAREA") as HTMLTextAreaElement;
    expect(box.value).toBe(`${incomeTable.languages.hi.family.words} `);
    fireEvent.change(box, { target: { value: `${box.value}150000` } });
    fetchMock.mockResolvedValueOnce(response("hi"));
    fireEvent.click(screen.getByRole("button", { name: tr("te", "clarify.sendAria") }));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenLastCalledWith(
        QUERY,
        "Hindi",
        [{ field: "annual_income_inr", text: "परिवार की आय 150000" }],
        undefined,
      ),
    );
  });
});
