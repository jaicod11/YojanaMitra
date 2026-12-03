// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { fetchMatches, toMatchResponse } from "@/lib/api";
import {
  END_GRACE_MS,
  MAX_LISTEN_MS,
  SILENCE_MS,
  cancelDictation,
  type DictationError,
} from "@/lib/dictation";
import { LANGUAGE_NAMES, MESSAGES, setUiLanguage, type Locale, type MessageKey } from "@/lib/i18n";
import { readingId, stopReading } from "@/lib/read-aloud";
import type { MatchResponse } from "@/lib/scheme-matches";
import { Route as IndexRoute } from "@/routes/index";
import {
  FakeRecognition,
  fakeVoice,
  installRecognition,
  installSynthesis,
  removeRecognition,
  removeSynthesis,
} from "@/test/fake-speech";

// Voice input and Listen on the whole page, with the browser's speech APIs
// replaced by scripted fakes and /match answered by fixtures: no microphone,
// no speaker, no network.

vi.mock("@tanstack/react-router", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@tanstack/react-router")>();
  return {
    ...actual,
    Link: ({ to, children }: { to: string; children: ReactNode }) => <a href={to}>{children}</a>,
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
beforeEach(() => {
  fetchMock.mockReset();
  installRecognition();
});
afterEach(() => {
  cleanup();
  cancelDictation();
  stopReading();
  removeRecognition();
  removeSynthesis();
  Reflect.deleteProperty(document, "visibilityState");
  vi.useRealTimers();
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
// Fixtures and driving the page
// ---------------------------------------------------------------------------

const QUERY = "my situation";
const WORDS = {
  en: { reason: "Your land and work fit this scheme.", q: "What is your family's yearly income?" },
  hi: {
    reason: "आपकी ज़मीन और काम इस योजना से मेल खाते हैं।",
    q: "आपके परिवार की सालाना आमदनी कितनी है?",
  },
  te: { reason: "మీ భూమి, పని ఈ పథకానికి సరిపోతాయి.", q: "మీ కుటుంబ సంవత్సర ఆదాయం ఎంత?" },
} as const;

function response(locale: Locale, field: string | null = "annual_income_inr"): MatchResponse {
  const scheme = (slug: string, status: string, documents: string[] = []) => ({
    slug,
    scheme_name: `Scheme ${slug}`,
    level: "central",
    status,
    reason: WORDS[locale].reason,
    matched_clause: null,
    unverified_conditions: [],
    unverified_verbatim: [],
    caveats: [],
    caveats_verbatim: [],
    requires_dependent_note: false,
    documents,
    apply_url: null,
    last_updated: null,
    source_url: null,
    checks: [],
  });
  return toMatchResponse({
    profile_confidence: [],
    clarifying_question: field ? WORDS[locale].q : null,
    clarifying_field: field,
    notice: null,
    results: [
      scheme("eligible-one", "eligible", ["Aadhaar Card", "Land records"]),
      scheme("needs-one", "needs_checking"),
      scheme("not-one", "not_eligible"),
    ],
  });
}

const tr = (locale: Locale, key: MessageKey) => MESSAGES[locale][key];

/** The text box: the description, or on the results screen the answer. */
function box(): HTMLTextAreaElement {
  return screen
    .getAllByRole("textbox")
    .find((el) => el.tagName === "TEXTAREA") as HTMLTextAreaElement;
}

function mic(locale: Locale = "en"): HTMLButtonElement {
  return screen.getByRole("button", { name: tr(locale, "speech.start") }) as HTMLButtonElement;
}

function stopMic(locale: Locale = "en"): HTMLButtonElement {
  return screen.getByRole("button", { name: tr(locale, "speech.stop") }) as HTMLButtonElement;
}

/** The "Listening" / "Stopped" line under the box. */
function liveRegion(): HTMLElement {
  return box().closest("form")!.querySelector<HTMLElement>('p[role="status"]')!;
}

const rec = () => FakeRecognition.last();

function languageTrigger(): HTMLElement {
  return document.querySelector<HTMLElement>('button[role="combobox"]')!;
}

function chooseLanguage(locale: Locale) {
  fireEvent.keyDown(languageTrigger(), { key: "Enter" });
  fireEvent.click(screen.getByRole("option", { name: LANGUAGE_NAMES[locale] }));
}

async function showResults(locale: Locale, result: MatchResponse = response(locale)) {
  fetchMock.mockResolvedValueOnce(result);
  fireEvent.change(box(), { target: { value: QUERY } });
  fireEvent.click(screen.getByRole("button", { name: new RegExp(tr(locale, "input.submit")) }));
  await screen.findByText(tr(locale, "results.heading"));
}

// ---------------------------------------------------------------------------
// The search box
// ---------------------------------------------------------------------------

describe("the microphone in the search box", () => {
  it("is not there where the browser has no SpeechRecognition (Firefox)", () => {
    removeRecognition();
    renderPage();
    expect(screen.queryByRole("button", { name: tr("en", "speech.start") })).toBeNull();
    expect(screen.queryByText(tr("en", "speech.privacy"))).toBeNull();
    expect(document.body.textContent).not.toMatch(/coming soon/i);
  });

  it.each(["SpeechRecognition", "webkitSpeechRecognition"] as const)(
    "is there with %s, with the privacy line under it",
    (name) => {
      removeRecognition();
      installRecognition(name);
      renderPage();
      expect(mic()).toBeTruthy();
      expect(screen.getByText(tr("en", "speech.privacy"))).toBeTruthy();
    },
  );

  it.each([
    ["en", "en-IN"],
    ["hi", "hi-IN"],
    ["te", "te-IN"],
  ] as const)("listens in the search language: %s is %s", (locale, lang) => {
    act(() => setUiLanguage(locale));
    renderPage();
    fireEvent.click(mic(locale));
    expect(FakeRecognition.instances).toHaveLength(1);
    expect(rec()).toMatchObject({ lang, continuous: true, interimResults: true, running: true });
  });

  it("a language switch while listening releases the microphone; the next start uses the new language", () => {
    renderPage();
    fireEvent.click(mic());
    const first = rec();
    chooseLanguage("hi");
    expect(first.aborts).toBe(1);
    expect(FakeRecognition.micOn()).toBe(false);
    fireEvent.click(mic("hi"));
    expect(rec()).not.toBe(first);
    expect(rec().lang).toBe("hi-IN");
  });

  it("shows interim words on their own line, and puts final words into the box after what was typed", () => {
    renderPage();
    fireEvent.change(box(), { target: { value: "I am a farmer" } });
    fireEvent.click(mic());
    act(() => rec().result([["from tel", false]]));
    const line = document.querySelector<HTMLElement>("[data-interim]")!;
    expect(line.textContent).toBe("from tel");
    expect(line.getAttribute("lang")).toBe("en");
    expect(line.className).toMatch(/italic/);
    expect(line.className).toMatch(/border-dashed/);
    expect(box().value).toBe("I am a farmer");

    act(() => rec().result([["from Telangana", true]]));
    expect(box().value).toBe("I am a farmer from Telangana");
    expect(document.querySelector("[data-interim]")).toBeNull();
  });

  it("listens again after the browser's pause, without adding words twice", () => {
    renderPage();
    fireEvent.click(mic());
    act(() => rec().result([["I am a farmer", true]]));
    act(() => rec().end());
    expect(rec().starts).toBe(2);
    expect(stopMic().getAttribute("aria-pressed")).toBe("true");
    expect(liveRegion().textContent).toBe(tr("en", "speech.listening"));
    // The browser resends the last phrase, then goes on.
    act(() => rec().result([["I am a farmer", true]]));
    expect(box().value).toBe("I am a farmer");
    act(() => rec().result([["I am a farmer from Telangana", true]], 1, [["I am a farmer", true]]));
    expect(box().value).toBe("I am a farmer from Telangana");
  });

  it("stops after 6 s of silence, and says nothing was heard", () => {
    vi.useFakeTimers();
    renderPage();
    fireEvent.click(mic());
    act(() => vi.advanceTimersByTime(SILENCE_MS - 1));
    expect(rec().stops).toBe(0);
    act(() => vi.advanceTimersByTime(1));
    expect(rec().stops).toBe(1);
    act(() => rec().end());
    expect(FakeRecognition.micOn()).toBe(false);
    expect(mic().getAttribute("aria-pressed")).toBe("false");
    expect(screen.getByRole("alert").textContent).toBe(tr("en", "speech.error.noSpeech"));
  });

  it("silence after words is a normal stop, keeping the words", () => {
    vi.useFakeTimers();
    renderPage();
    fireEvent.click(mic());
    act(() => rec().result([["I am a farmer", true]]));
    act(() => vi.advanceTimersByTime(SILENCE_MS));
    expect(rec().stops).toBe(1);
    act(() => rec().end());
    expect(screen.queryByRole("alert")).toBeNull();
    expect(liveRegion().textContent).toBe(tr("en", "speech.stopped"));
    expect(box().value).toBe("I am a farmer");
  });

  it("stops after 2 minutes in all, even while words keep coming", () => {
    vi.useFakeTimers();
    renderPage();
    fireEvent.click(mic());
    for (let elapsed = 5_000; elapsed < MAX_LISTEN_MS; elapsed += 5_000) {
      act(() => vi.advanceTimersByTime(5_000));
      act(() => rec().result([["still talking", false]]));
    }
    expect(rec().stops).toBe(0);
    act(() => vi.advanceTimersByTime(5_000));
    expect(rec().stops).toBe(1);
    act(() => rec().end());
    expect(FakeRecognition.micOn()).toBe(false);
    expect(mic().getAttribute("aria-pressed")).toBe("false");
  });

  it("Stop releases the microphone and keeps the last final words", () => {
    renderPage();
    fireEvent.click(mic());
    act(() => rec().result([["I am a", false]]));
    fireEvent.click(stopMic());
    expect(rec().stops).toBe(1);
    act(() => rec().result([["I am a farmer", true]]));
    act(() => rec().end());
    expect(FakeRecognition.micOn()).toBe(false);
    expect(rec().starts).toBe(1);
    expect(box().value).toBe("I am a farmer");
    expect(mic().getAttribute("aria-pressed")).toBe("false");
    expect(liveRegion().textContent).toBe(tr("en", "speech.stopped"));
  });

  it("Stop releases the microphone even when the browser never says it has ended", () => {
    vi.useFakeTimers();
    renderPage();
    fireEvent.click(mic());
    fireEvent.click(stopMic());
    act(() => vi.advanceTimersByTime(END_GRACE_MS));
    expect(rec().aborts).toBe(1);
    expect(FakeRecognition.micOn()).toBe(false);
    expect(mic().getAttribute("aria-pressed")).toBe("false");
  });

  it("submitting releases the microphone; only the person's own click sends, and only the box's text", async () => {
    renderPage();
    fireEvent.change(box(), { target: { value: "I am a farmer" } });
    fireEvent.click(mic());
    act(() => rec().result([["from", false]]));
    fetchMock.mockReturnValueOnce(new Promise(() => {}));
    const recognizer = rec();
    fireEvent.click(screen.getByRole("button", { name: new RegExp(tr("en", "input.submit")) }));
    expect(recognizer.aborts).toBe(1);
    expect(recognizer.onresult).toBeNull();
    expect(FakeRecognition.micOn()).toBe(false);
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    expect(fetchMock).toHaveBeenLastCalledWith("I am a farmer", "English", undefined, undefined);
  });

  it("a hidden tab releases the microphone", () => {
    renderPage();
    fireEvent.click(mic());
    act(() => document.dispatchEvent(new Event("visibilitychange")));
    expect(rec().stops).toBe(0);
    Object.defineProperty(document, "visibilityState", { value: "hidden", configurable: true });
    act(() => document.dispatchEvent(new Event("visibilitychange")));
    expect(rec().stops).toBe(1);
    act(() => rec().end());
    expect(FakeRecognition.micOn()).toBe(false);
    expect(rec().starts).toBe(1);
  });

  it("the page going away releases the microphone", () => {
    const { unmount } = renderPage();
    fireEvent.click(mic());
    unmount();
    expect(rec().aborts).toBe(1);
    expect(FakeRecognition.micOn()).toBe(false);
  });

  it("never submits by itself", async () => {
    vi.useFakeTimers();
    renderPage();
    fireEvent.click(mic());
    act(() => rec().result([["I am a farmer from Telangana", true]]));
    act(() => vi.advanceTimersByTime(SILENCE_MS));
    act(() => rec().end());
    act(() => vi.advanceTimersByTime(MAX_LISTEN_MS * 2));
    await act(async () => {});
    expect(fetchMock).not.toHaveBeenCalled();
    expect(box().value).toBe("I am a farmer from Telangana");
    expect(screen.getByText(tr("en", "input.heading"))).toBeTruthy();
    const send = screen.getByRole("button", { name: new RegExp(tr("en", "input.submit")) });
    expect((send as HTMLButtonElement).disabled).toBe(false);
  });

  describe.each(["en", "hi", "te"] as const)("errors, in %s", (locale) => {
    beforeEach(() => act(() => setUiLanguage(locale)));

    it.each<[string, DictationError]>([
      ["not-allowed", "permission"],
      ["service-not-allowed", "permission"],
      ["audio-capture", "audioCapture"],
      ["network", "network"],
      ["language-not-supported", "language"],
      ["bad-grammar", "other"],
    ])("the browser's %s error shows the %s message", (code, kind) => {
      renderPage();
      fireEvent.click(mic(locale));
      act(() => {
        rec().error(code);
        rec().end();
      });
      expect(screen.getByRole("alert").textContent).toBe(tr(locale, `speech.error.${kind}`));
      expect(mic(locale).getAttribute("aria-pressed")).toBe("false");
      expect(rec().starts).toBe(1);
      expect(FakeRecognition.micOn()).toBe(false);
    });

    it("no speech at all shows the no-speech message", () => {
      vi.useFakeTimers();
      renderPage();
      fireEvent.click(mic(locale));
      act(() => vi.advanceTimersByTime(SILENCE_MS));
      act(() => rec().end());
      expect(screen.getByRole("alert").textContent).toBe(tr(locale, "speech.error.noSpeech"));
    });

    it("a browser that won't start shows an error, not a stuck 'Listening'", () => {
      FakeRecognition.refuseStart = true;
      renderPage();
      fireEvent.click(mic(locale));
      expect(screen.getByRole("alert").textContent).toBe(tr(locale, "speech.error.other"));
      expect(mic(locale).getAttribute("aria-pressed")).toBe("false");
      expect(liveRegion().textContent).not.toBe(tr(locale, "speech.listening"));
    });

    it("the next start clears the error", () => {
      renderPage();
      fireEvent.click(mic(locale));
      act(() => {
        rec().error("network");
        rec().end();
      });
      fireEvent.click(mic(locale));
      expect(screen.queryByRole("alert")).toBeNull();
      expect(liveRegion().textContent).toBe(tr(locale, "speech.listening"));
    });
  });

  it("the browser's 'aborted' shows no error", () => {
    renderPage();
    fireEvent.click(mic());
    fireEvent.click(stopMic());
    act(() => {
      rec().error("aborted");
      rec().end();
    });
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("the button says what it does, shows its state by icon and text, and is a 44 px keyboard button", () => {
    renderPage();
    const button = mic();
    expect(button.tagName).toBe("BUTTON");
    expect(button.type).toBe("button"); // pressing it never submits the form
    expect(button.getAttribute("aria-pressed")).toBe("false");
    expect(button.className).toMatch(/\bsize-11\b/);
    expect(button.tabIndex).toBe(0);
    button.focus();
    expect(document.activeElement).toBe(button);
    expect(liveRegion().getAttribute("aria-live")).toBe("polite");
    expect(liveRegion().textContent).toBe("");
    const idleIcon = button.querySelector("svg")!.getAttribute("class");

    fireEvent.click(button);
    const on = stopMic();
    expect(on).toBe(button);
    expect(on.getAttribute("aria-pressed")).toBe("true");
    expect(on.querySelector("svg")!.getAttribute("class")).not.toBe(idleIcon);
    expect(liveRegion().textContent).toBe(tr("en", "speech.listening"));
    expect(liveRegion().querySelector("svg")).not.toBeNull();
    expect(fetchMock).not.toHaveBeenCalled();

    fireEvent.click(on);
    act(() => rec().end());
    expect(mic().getAttribute("aria-pressed")).toBe("false");
    expect(liveRegion().textContent).toBe(tr("en", "speech.stopped"));
  });
});

// ---------------------------------------------------------------------------
// The follow-up box
// ---------------------------------------------------------------------------

describe("the microphone in the follow-up box", () => {
  it("listens in the original search's language, whatever the UI language now", async () => {
    renderPage();
    chooseLanguage("hi");
    await showResults("hi");
    chooseLanguage("te");
    fireEvent.click(mic("te"));
    expect(rec().lang).toBe("hi-IN");
    act(() => rec().result([["डेढ़", false]]));
    expect(document.querySelector("[data-interim]")!.getAttribute("lang")).toBe("hi");
    // A UI switch doesn't change what it listens in, so it keeps listening.
    chooseLanguage("en");
    expect(rec().running).toBe(true);
    expect(rec().aborts).toBe(0);
  });

  it("fills the box only; the person's send sends exactly it and releases the microphone", async () => {
    renderPage();
    await showResults("en", response("en", "age"));
    fireEvent.click(mic());
    act(() => rec().result([["52", true]]));
    expect(box().value).toBe("52");
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const recognizer = rec();
    fetchMock.mockResolvedValueOnce(response("en", null));
    fireEvent.click(screen.getByRole("button", { name: tr("en", "clarify.sendAria") }));
    expect(recognizer.aborts).toBe(1);
    expect(FakeRecognition.micOn()).toBe(false);
    await waitFor(() =>
      expect(fetchMock).toHaveBeenLastCalledWith(
        QUERY,
        "English",
        [{ field: "age", text: "52" }],
        undefined,
      ),
    );
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it.each([
    ["en", "one and a half lakh"],
    ["hi", "डेढ़ लाख"],
    ["te", "లక్షన్నర"],
  ] as const)(
    "an income said in words (%s) stays as it is, with a hint to type the number",
    async (locale, words) => {
      act(() => setUiLanguage(locale));
      renderPage();
      await showResults(locale);
      expect(screen.queryByText(tr(locale, "speech.numberHint"))).toBeNull();
      fireEvent.click(mic(locale));
      act(() => rec().result([[words, true]]));
      expect(box().value).toBe(words);
      expect(screen.getByText(tr(locale, "speech.numberHint"))).toBeTruthy();
      // The person types the number: the hint goes.
      fireEvent.change(box(), { target: { value: `${words} 150000` } });
      expect(screen.queryByText(tr(locale, "speech.numberHint"))).toBeNull();
    },
  );

  it("an age said as 'बावन' gets the hint; said with digits it doesn't", async () => {
    act(() => setUiLanguage("hi"));
    renderPage();
    await showResults("hi", response("hi", "age"));
    fireEvent.click(mic("hi"));
    act(() => rec().result([["बावन साल", true]]));
    expect(box().value).toBe("बावन साल");
    expect(screen.getByText(tr("hi", "speech.numberHint"))).toBeTruthy();
    fireEvent.change(box(), { target: { value: "" } });
    act(() => rec().result([["52 साल", true]], 1, [["बावन साल", true]]));
    expect(box().value).toBe("52 साल");
    expect(screen.queryByText(tr("hi", "speech.numberHint"))).toBeNull();
  });

  it("no hint for a question that isn't a number, or for typed words", async () => {
    renderPage();
    await showResults("en", response("en", "state"));
    fireEvent.click(mic());
    act(() => rec().result([["Telangana", true]]));
    expect(box().value).toBe("Telangana");
    expect(screen.queryByText(tr("en", "speech.numberHint"))).toBeNull();
    cleanup();

    renderPage();
    await showResults("en", response("en", "age"));
    fireEvent.change(box(), { target: { value: "fifty two" } });
    expect(screen.queryByText(tr("en", "speech.numberHint"))).toBeNull();
  });

  it("Start over releases the microphone", async () => {
    renderPage();
    await showResults("en");
    fireEvent.click(mic());
    const recognizer = rec();
    fireEvent.click(screen.getByRole("button", { name: tr("en", "action.startOver") }));
    expect(recognizer.aborts).toBe(1);
    expect(FakeRecognition.micOn()).toBe(false);
  });

  it("Search again releases the microphone", async () => {
    renderPage();
    await showResults("en");
    chooseLanguage("hi");
    fireEvent.click(mic("hi"));
    const recognizer = rec();
    fetchMock.mockReturnValueOnce(new Promise(() => {}));
    fireEvent.click(screen.getByRole("button", { name: tr("hi", "results.searchAgain.button") }));
    await waitFor(() => expect(recognizer.aborts).toBe(1));
    expect(FakeRecognition.micOn()).toBe(false);
  });
});

// ---------------------------------------------------------------------------
// Listen
// ---------------------------------------------------------------------------

/** The Listen / Stop buttons, card by card in the order shown. */
function listenButtons(locale: Locale = "en"): HTMLButtonElement[] {
  const names = [tr(locale, "listen.startAria"), tr(locale, "listen.stopAria")];
  return screen
    .queryAllByRole("button")
    .filter((b) => names.includes(b.getAttribute("aria-label") ?? "")) as HTMLButtonElement[];
}

const pressed = (locale: Locale = "en") =>
  listenButtons(locale).map((b) => b.getAttribute("aria-pressed") === "true");

describe("Listen on each card", () => {
  it("is not there where the browser has no speechSynthesis", async () => {
    renderPage();
    await showResults("en");
    expect(listenButtons()).toEqual([]);
  });

  it("waits for the voices to load, then shows on every card", async () => {
    const synth = installSynthesis([]);
    renderPage();
    await showResults("en");
    expect(listenButtons()).toEqual([]);
    act(() => synth.loadVoices([fakeVoice("en-IN")]));
    expect(listenButtons()).toHaveLength(3);
    expect(listenButtons()[0]!.textContent).toBe(tr("en", "listen.start"));
  });

  it("is not there when the device has no voice for the results' language", async () => {
    const synth = installSynthesis([fakeVoice("en-US"), fakeVoice("en-IN")]);
    renderPage();
    chooseLanguage("hi");
    await showResults("hi");
    expect(listenButtons("hi")).toEqual([]);
    // The UI in English doesn't change the results' language.
    chooseLanguage("en");
    expect(listenButtons()).toEqual([]);
    act(() => synth.loadVoices([...synth.voices, fakeVoice("hi-IN")]));
    expect(listenButtons()).toHaveLength(3);
    cleanup();

    installSynthesis([fakeVoice("hi-IN"), fakeVoice("en-IN")]);
    renderPage();
    chooseLanguage("te");
    await showResults("te");
    expect(listenButtons("te")).toEqual([]);
  });

  it("reads the status and reason in the results' language, then the name and documents in English", async () => {
    const enIN = fakeVoice("en-IN");
    const hiIN = fakeVoice("hi-IN");
    const synth = installSynthesis([fakeVoice("en-US"), enIN, hiIN]);
    renderPage();
    chooseLanguage("hi");
    await showResults("hi");
    // The UI goes Telugu; the results, and so what is read, stay Hindi.
    chooseLanguage("te");
    fireEvent.click(listenButtons("te")[0]!);
    expect(synth.spoken.map((u) => [u.text, u.lang, u.voice])).toEqual([
      [MESSAGES.hi["status.eligible"], "hi-IN", hiIN],
      [WORDS.hi.reason, "hi-IN", hiIN],
      ["Scheme eligible-one", "en-IN", enIN],
      ["Aadhaar Card. Land records", "en-IN", enIN],
    ]);
  });

  it("any English voice reads the English parts when there is no en-IN one", async () => {
    const enGB = fakeVoice("en-GB");
    const synth = installSynthesis([enGB]);
    renderPage();
    await showResults("en");
    fireEvent.click(listenButtons()[0]!);
    expect(synth.spoken.map((u) => [u.lang, u.voice])).toEqual([
      ["en-GB", enGB],
      ["en-GB", enGB],
      ["en-GB", enGB],
      ["en-GB", enGB],
    ]);
  });

  it("toggles Listen and Stop with aria-pressed, and reads one card at a time", async () => {
    const synth = installSynthesis([fakeVoice("en-IN")]);
    renderPage();
    await showResults("en");
    expect(pressed()).toEqual([false, false, false]);

    fireEvent.click(listenButtons()[0]!);
    expect(pressed()).toEqual([true, false, false]);
    expect(listenButtons()[0]!.getAttribute("aria-label")).toBe(tr("en", "listen.stopAria"));
    expect(listenButtons()[0]!.textContent).toBe(tr("en", "listen.stop"));

    fireEvent.click(listenButtons()[1]!);
    expect(pressed()).toEqual([false, true, false]);
    expect(synth.queue.map((u) => u.text)).toEqual([
      MESSAGES.en["status.needs_checking"],
      WORDS.en.reason,
      "Scheme needs-one",
    ]);

    fireEvent.click(listenButtons()[1]!);
    expect(pressed()).toEqual([false, false, false]);
    expect(synth.queue).toEqual([]);
  });

  it("goes back to Listen when the card has been read", async () => {
    const synth = installSynthesis([fakeVoice("en-IN")]);
    renderPage();
    await showResults("en");
    fireEvent.click(listenButtons()[2]!);
    expect(pressed()).toEqual([false, false, true]);
    act(() => synth.playAll());
    expect(pressed()).toEqual([false, false, false]);
  });

  it("a language switch stops reading", async () => {
    const synth = installSynthesis([fakeVoice("en-IN")]);
    renderPage();
    await showResults("en");
    fireEvent.click(listenButtons()[0]!);
    chooseLanguage("hi");
    expect(readingId()).toBeNull();
    expect(synth.queue).toEqual([]);
    expect(pressed("hi")).toEqual([false, false, false]);
  });

  it("'Search again' stops reading", async () => {
    const synth = installSynthesis([fakeVoice("en-IN")]);
    renderPage();
    await showResults("en");
    chooseLanguage("hi");
    fireEvent.click(listenButtons("hi")[0]!);
    expect(readingId()).toBe("eligible-one");
    fetchMock.mockReturnValueOnce(new Promise(() => {}));
    fireEvent.click(screen.getByRole("button", { name: tr("hi", "results.searchAgain.button") }));
    expect(readingId()).toBeNull();
    expect(synth.queue).toEqual([]);
  });

  it("answering the question (a new request) stops reading", async () => {
    const synth = installSynthesis([fakeVoice("en-IN")]);
    renderPage();
    await showResults("en", response("en", "age"));
    fireEvent.click(listenButtons()[0]!);
    fireEvent.change(box(), { target: { value: "52" } });
    fetchMock.mockReturnValueOnce(new Promise(() => {}));
    fireEvent.click(screen.getByRole("button", { name: tr("en", "clarify.sendAria") }));
    expect(readingId()).toBeNull();
    expect(synth.queue).toEqual([]);
  });

  it("Start over, then a new search, stops reading", async () => {
    const synth = installSynthesis([fakeVoice("en-IN")]);
    renderPage();
    await showResults("en");
    fireEvent.click(listenButtons()[0]!);
    fireEvent.click(screen.getByRole("button", { name: tr("en", "action.startOver") }));
    expect(readingId()).toBeNull();
    expect(synth.queue).toEqual([]);
    await showResults("en");
    expect(pressed()).toEqual([false, false, false]);
  });

  it("the page going away stops reading", async () => {
    const synth = installSynthesis([fakeVoice("en-IN")]);
    const { unmount } = renderPage();
    await showResults("en");
    fireEvent.click(listenButtons()[0]!);
    unmount();
    expect(readingId()).toBeNull();
    expect(synth.queue).toEqual([]);
  });

  it("Listen stops the microphone, and the microphone stops Listen", async () => {
    const synth = installSynthesis([fakeVoice("en-IN")]);
    renderPage();
    await showResults("en");
    fireEvent.click(mic());
    const recognizer = rec();
    fireEvent.click(listenButtons()[0]!);
    expect(recognizer.aborts).toBe(1);
    expect(FakeRecognition.micOn()).toBe(false);
    expect(mic().getAttribute("aria-pressed")).toBe("false");
    expect(pressed()).toEqual([true, false, false]);

    fireEvent.click(mic());
    expect(pressed()).toEqual([false, false, false]);
    expect(synth.queue).toEqual([]);
    expect(rec().running).toBe(true);
  });
});
