// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { MESSAGES } from "@/lib/i18n";
import {
  SPEECH_LANG,
  cardSegments,
  readAloud,
  readingId,
  stopReading,
  voiceFor,
} from "@/lib/read-aloud";
import { FakeSynthesis, fakeVoice, installSynthesis, removeSynthesis } from "@/test/fake-speech";

const scheme = {
  status: "needs_checking" as const,
  reason: "आपकी ज़मीन इस योजना से मेल खाती है।",
  scheme_name: "PM Kisan",
  documents: ["Aadhaar Card", " Land records ", ""],
};

describe("cardSegments", () => {
  it("reads the status and the reason in the results' language, then the name and documents in English", () => {
    expect(cardSegments(scheme, "hi")).toEqual([
      { text: MESSAGES.hi["status.needs_checking"], locale: "hi" },
      { text: scheme.reason, locale: "hi" },
      { text: "PM Kisan", locale: "en" },
      { text: "Aadhaar Card. Land records", locale: "en" },
    ]);
  });

  it("uses each status's label in that language", () => {
    for (const locale of ["en", "hi", "te"] as const)
      for (const status of ["eligible", "needs_checking", "not_eligible"] as const)
        expect(cardSegments({ ...scheme, status }, locale)[0]).toEqual({
          text: MESSAGES[locale][`status.${status}`],
          locale,
        });
  });

  it("leaves out what is empty", () => {
    expect(cardSegments({ ...scheme, reason: "  ", documents: [] }, "te")).toEqual([
      { text: MESSAGES.te["status.needs_checking"], locale: "te" },
      { text: "PM Kisan", locale: "en" },
    ]);
  });
});

describe("voiceFor", () => {
  const enUS = fakeVoice("en-US");
  const enIN = fakeVoice("en-IN");
  const enGB = fakeVoice("en_GB");
  const hiIN = fakeVoice("hi-IN");
  const teIN = fakeVoice("te_IN");

  it("prefers the Indian voice, else any voice of the language", () => {
    expect(voiceFor([enUS, enIN, hiIN], "en")).toBe(enIN);
    expect(voiceFor([enUS, hiIN], "en")).toBe(enUS);
    expect(voiceFor([enGB], "en")).toBe(enGB);
    expect(voiceFor([enUS, hiIN], "hi")).toBe(hiIN);
  });

  it("of equally good voices, takes one on the device before an online one", () => {
    const onlineIN = fakeVoice("en-IN", "Google English (India)", false);
    const localIN = fakeVoice("en-IN", "Rishi");
    const localUS = fakeVoice("en-US", "Samantha");
    const onlineHI = fakeVoice("hi-IN", "Google हिन्दी", false);
    expect(voiceFor([onlineIN, localIN], "en")).toBe(localIN);
    // en-IN still comes first, even online.
    expect(voiceFor([localUS, onlineIN], "en")).toBe(onlineIN);
    // An online voice is used when it is the only one.
    expect(voiceFor([onlineHI, localUS], "hi")).toBe(onlineHI);
  });

  it("reads 'te_IN' as 'te-IN', in any case", () => {
    expect(voiceFor([teIN], "te")).toBe(teIN);
    expect(voiceFor([fakeVoice("HI-in")], "hi")?.lang).toBe("HI-in");
  });

  it("is null when the device has no voice of the language: Hindi is never an English voice", () => {
    expect(voiceFor([enUS, enIN], "hi")).toBeNull();
    expect(voiceFor([enIN, hiIN], "te")).toBeNull();
    expect(voiceFor([], "en")).toBeNull();
    // "hi" is a language, not the start of some other one's code.
    expect(voiceFor([fakeVoice("hil-PH")], "hi")).toBeNull();
  });
});

describe("readAloud", () => {
  let synth: FakeSynthesis;
  beforeEach(() => {
    synth = installSynthesis();
  });
  afterEach(() => {
    stopReading();
    removeSynthesis();
  });

  const segments = cardSegments(scheme, "hi");

  it("gives each utterance its language's voice and lang, in order", () => {
    const enIN = fakeVoice("en-IN");
    const hiIN = fakeVoice("hi_IN");
    readAloud("pm-kisan", segments, [fakeVoice("en-US"), enIN, hiIN]);
    expect(synth.spoken.map((u) => [u.text, u.lang, u.voice])).toEqual([
      [MESSAGES.hi["status.needs_checking"], "hi-IN", hiIN],
      [scheme.reason, "hi-IN", hiIN],
      ["PM Kisan", "en-IN", enIN],
      ["Aadhaar Card. Land records", "en-IN", enIN],
    ]);
    expect(readingId()).toBe("pm-kisan");
  });

  it("any English voice reads the English parts when there is no en-IN one", () => {
    const enUS = fakeVoice("en-US");
    readAloud("pm-kisan", segments, [enUS, fakeVoice("hi-IN")]);
    expect(synth.spoken.slice(2).map((u) => [u.lang, u.voice])).toEqual([
      ["en-US", enUS],
      ["en-US", enUS],
    ]);
  });

  it("with no English voice, the English parts still say they are en-IN", () => {
    readAloud("pm-kisan", segments, [fakeVoice("hi-IN")]);
    expect(synth.spoken.slice(2).map((u) => [u.lang, u.voice])).toEqual([
      [SPEECH_LANG.en, null],
      [SPEECH_LANG.en, null],
    ]);
  });

  it("is done when the last utterance ends", () => {
    readAloud("pm-kisan", segments, [fakeVoice("hi-IN")]);
    synth.queue.shift()!.onend?.();
    expect(readingId()).toBe("pm-kisan");
    synth.playAll();
    expect(readingId()).toBeNull();
  });

  it("reads one card at a time: a second card cancels the first", () => {
    const voices = [fakeVoice("hi-IN"), fakeVoice("en-IN")];
    readAloud("first", segments, voices);
    const firstLast = synth.spoken.at(-1)!;
    const cancels = synth.cancels;
    readAloud("second", segments, voices);
    expect(synth.cancels).toBe(cancels + 1);
    expect(synth.queue).toHaveLength(segments.length);
    expect(readingId()).toBe("second");
    // The cancelled card's late "end" can't clear the new one.
    firstLast.onend?.();
    firstLast.onerror?.();
    expect(readingId()).toBe("second");
  });

  it("an error stops the rest of the card", () => {
    readAloud("pm-kisan", segments, [fakeVoice("hi-IN")]);
    synth.failNext();
    expect(readingId()).toBeNull();
    expect(synth.queue).toEqual([]);
  });

  it("stopReading() cancels the speech and clears the card", () => {
    readAloud("pm-kisan", segments, [fakeVoice("hi-IN")]);
    const last = synth.spoken.at(-1)!;
    stopReading();
    expect(readingId()).toBeNull();
    expect(synth.queue).toEqual([]);
    readAloud("other", segments, [fakeVoice("hi-IN")]);
    last.onend?.();
    expect(readingId()).toBe("other");
  });

  it("does nothing where speechSynthesis doesn't exist", () => {
    removeSynthesis();
    readAloud("pm-kisan", segments, [fakeVoice("hi-IN")]);
    expect(readingId()).toBeNull();
    expect(() => stopReading()).not.toThrow();
  });
});
