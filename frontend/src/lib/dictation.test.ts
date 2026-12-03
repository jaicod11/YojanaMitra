import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  END_GRACE_MS,
  MAX_LISTEN_MS,
  NUMERIC_FIELDS,
  RECOGNITION_LANG,
  SILENCE_MS,
  Session,
  appendTranscript,
  cancelDictation,
  errorKind,
  hasDigit,
  newWords,
  recognitionConstructor,
  type DictationError,
} from "@/lib/dictation";
import { FakeRecognition } from "@/test/fake-speech";

describe("the recognition language", () => {
  it("is the Indian variant of the search language", () => {
    expect(RECOGNITION_LANG).toEqual({ en: "en-IN", hi: "hi-IN", te: "te-IN" });
  });

  it("there is no recognizer on the server", () => {
    expect(typeof window).toBe("undefined");
    expect(recognitionConstructor()).toBeNull();
  });
});

describe("errorKind", () => {
  it.each<[string, DictationError | null]>([
    ["aborted", null],
    ["not-allowed", "permission"],
    ["service-not-allowed", "permission"],
    ["no-speech", "noSpeech"],
    ["audio-capture", "audioCapture"],
    ["network", "network"],
    ["language-not-supported", "language"],
    ["bad-grammar", "other"],
    ["something-new", "other"],
  ])("%s is %s", (code, kind) => {
    expect(errorKind(code)).toBe(kind);
  });
});

describe("the text helpers", () => {
  it("appendTranscript adds one space between, and trims what is added", () => {
    expect(appendTranscript("", "  I am a farmer ")).toBe("I am a farmer");
    expect(appendTranscript("   ", "hello")).toBe("hello");
    expect(appendTranscript("I am a farmer", "from Telangana")).toBe(
      "I am a farmer from Telangana",
    );
    expect(appendTranscript("परिवार की आय ", "डेढ़ लाख")).toBe("परिवार की आय डेढ़ लाख");
    expect(appendTranscript("line one\n", "two")).toBe("line one\ntwo");
    expect(appendTranscript("kept", "   ")).toBe("kept");
  });

  it("hasDigit reads Latin, Devanagari and Telugu digits, not number words", () => {
    expect(hasDigit("52")).toBe(true);
    expect(hasDigit("उम्र ५२")).toBe(true);
    expect(hasDigit("వయసు ౫౨")).toBe(true);
    expect(hasDigit("बावन")).toBe(false);
    expect(hasDigit("fifty two")).toBe(false);
    expect(hasDigit("యాభై రెండు")).toBe(false);
    expect(hasDigit("")).toBe(false);
  });

  it("newWords drops a repeated final and keeps only what a growing one adds", () => {
    expect(newWords("", "I am a farmer")).toBe("I am a farmer");
    expect(newWords("I am a farmer", "I am a farmer")).toBe("");
    expect(newWords("I am a farmer", " i am a Farmer ")).toBe("");
    expect(newWords("I am a farmer", "I am a farmer from Telangana")).toBe("from Telangana");
    expect(newWords("I am a farmer", "from Telangana")).toBe("from Telangana");
    // A word that only starts the same is a new word, not a repeat.
    expect(newWords("I am", "I amend it")).toBe("I amend it");
    expect(newWords("मेरी उम्र", "मेरी उम्र बावन साल")).toBe("बावन साल");
  });

  it("NUMERIC_FIELDS are the backend's numeric reply fields", () => {
    const answers = readFileSync(
      fileURLToPath(new URL("../../../backend/app/answers.py", import.meta.url)),
      "utf8",
    );
    const line = /^NUMERIC_FIELDS = \(([^)]*)\)/m.exec(answers)?.[1];
    expect(line).toBeDefined();
    const backend = [...line!.matchAll(/"([a-z_]+)"/g)].map((m) => m[1]);
    expect([...NUMERIC_FIELDS].sort()).toEqual([...backend].sort());
  });
});

// ---------------------------------------------------------------------------
// One dictation, against a scripted recognizer
// ---------------------------------------------------------------------------

type Ended = DictationError | null | "not yet";

function begin(lang = "hi-IN") {
  const finals: string[] = [];
  const interims: string[] = [];
  let ended: Ended = "not yet";
  const onEnd = vi.fn((error: DictationError | null) => {
    ended = error;
  });
  const session = new Session(FakeRecognition, lang, {
    onFinal: (text) => finals.push(text),
    onInterim: (text) => interims.push(text),
    onEnd,
  });
  session.start();
  return {
    session,
    finals,
    interims,
    onEnd,
    ended: () => ended,
    rec: () => FakeRecognition.last(),
  };
}

beforeEach(() => {
  FakeRecognition.reset();
  vi.useFakeTimers();
});
afterEach(() => {
  cancelDictation();
  vi.useRealTimers();
});

describe("Session", () => {
  it("starts one continuous recognizer with interim results, in its language", () => {
    const { rec } = begin("te-IN");
    expect(FakeRecognition.instances).toHaveLength(1);
    expect(rec()).toMatchObject({
      lang: "te-IN",
      continuous: true,
      interimResults: true,
      maxAlternatives: 1,
      starts: 1,
      running: true,
    });
  });

  it("keeps interim words apart until they are final", () => {
    const { rec, finals, interims } = begin();
    rec().result([["मेरी उम्र", false]]);
    expect(finals).toEqual([]);
    expect(interims.at(-1)).toBe("मेरी उम्र");
    rec().result([["मेरी उम्र बावन साल", true]]);
    expect(finals).toEqual(["मेरी उम्र बावन साल"]);
    expect(interims.at(-1)).toBe("");
    // A later phrase: final words at index 0 are not added again.
    rec().result([["है", false]], 1, [["मेरी उम्र बावन साल", true]]);
    expect(finals).toEqual(["मेरी उम्र बावन साल"]);
    expect(interims.at(-1)).toBe("है");
  });

  it("adds a result index's final words once, even when the browser resends them", () => {
    const { rec, finals } = begin("en-IN");
    rec().result([["I am a farmer", true]]);
    // The browser's own repeat of index 0.
    rec().result([["I am a farmer", true]]);
    expect(finals).toEqual(["I am a farmer"]);
    rec().result([["from Telangana", true]], 1, [["I am a farmer", true]]);
    expect(finals).toEqual(["I am a farmer", "from Telangana"]);
  });

  it("a browser that resends every earlier final with each event adds each once", () => {
    const { rec, finals } = begin("en-IN");
    rec().result([["I am a farmer", true]]);
    rec().result([
      ["I am a farmer", true],
      ["from Telangana", true],
    ]);
    rec().result([
      ["I am a farmer", true],
      ["from Telangana", true],
      ["with two acres", true],
    ]);
    expect(finals).toEqual(["I am a farmer", "from Telangana", "with two acres"]);
  });

  it("restarts after the browser's pause, without the words captured before", () => {
    const { rec, finals, onEnd } = begin("en-IN");
    rec().result([["I am a farmer", true]]);
    rec().end(); // the browser stopped at a pause; nobody pressed Stop
    expect(onEnd).not.toHaveBeenCalled();
    expect(rec().starts).toBe(2);
    expect(rec().running).toBe(true);
    // Result indexes start over; the browser resends the last phrase first.
    rec().result([["I am a farmer", true]]);
    expect(finals).toEqual(["I am a farmer"]);
    rec().result([["I am a farmer from Telangana", true]], 1, [["I am a farmer", true]]);
    expect(finals).toEqual(["I am a farmer", "from Telangana"]);
    rec().result([["with two acres", true]], 2, [
      ["I am a farmer", true],
      ["I am a farmer from Telangana", true],
    ]);
    expect(finals).toEqual(["I am a farmer", "from Telangana", "with two acres"]);
  });

  it("starts a new recognizer when the browser won't start the same one again", () => {
    FakeRecognition.refuseRestart = true;
    const { rec, finals, onEnd } = begin("en-IN");
    const first = rec();
    first.result([["I am a farmer", true]]);
    first.end();
    expect(FakeRecognition.instances).toHaveLength(2);
    expect(rec()).not.toBe(first);
    expect(rec()).toMatchObject({ lang: "en-IN", running: true, continuous: true });
    // The old one's late events change nothing.
    expect(first.onresult).toBeNull();
    rec().result([["I am a farmer", true]]);
    rec().result([["from Telangana", true]], 1, [["I am a farmer", true]]);
    expect(finals).toEqual(["I am a farmer", "from Telangana"]);
    expect(onEnd).not.toHaveBeenCalled();
  });

  it("stops after SILENCE_MS with nothing heard, as no speech", () => {
    const { rec, ended } = begin();
    vi.advanceTimersByTime(SILENCE_MS - 1);
    expect(rec().stops).toBe(0);
    vi.advanceTimersByTime(1);
    expect(rec().stops).toBe(1);
    rec().end();
    expect(ended()).toBe("noSpeech");
    expect(FakeRecognition.micOn()).toBe(false);
    expect(rec().starts).toBe(1);
  });

  it("each result restarts the silence clock; silence after words is a normal stop", () => {
    const { rec, ended, finals } = begin();
    vi.advanceTimersByTime(SILENCE_MS - 1000);
    rec().result([["मेरी", false]]);
    vi.advanceTimersByTime(SILENCE_MS - 1000);
    rec().result([["मेरी उम्र", true]]);
    vi.advanceTimersByTime(SILENCE_MS - 1);
    expect(rec().stops).toBe(0);
    vi.advanceTimersByTime(1);
    expect(rec().stops).toBe(1);
    rec().end();
    expect(ended()).toBeNull();
    expect(finals).toEqual(["मेरी उम्र"]);
  });

  it("stops after MAX_LISTEN_MS in all, however much is said", () => {
    const { rec, ended } = begin();
    let elapsed = 0;
    while (elapsed < MAX_LISTEN_MS - 5_000) {
      vi.advanceTimersByTime(5_000);
      elapsed += 5_000;
      rec().result([["बोल रहा हूँ", false]]);
    }
    expect(rec().stops).toBe(0);
    vi.advanceTimersByTime(MAX_LISTEN_MS - elapsed);
    expect(rec().stops).toBe(1);
    rec().end();
    expect(ended()).toBeNull();
    expect(FakeRecognition.micOn()).toBe(false);
  });

  it("stop() keeps the final words the browser still sends, then ends without restarting", () => {
    const { session, rec, finals, ended } = begin("en-IN");
    rec().result([["I am a", false]]);
    session.stop();
    expect(rec().stops).toBe(1);
    rec().result([["I am a farmer", true]]);
    expect(finals).toEqual(["I am a farmer"]);
    rec().end();
    expect(ended()).toBeNull();
    expect(rec().starts).toBe(1);
    expect(FakeRecognition.micOn()).toBe(false);
  });

  it("aborts when the browser doesn't end within END_GRACE_MS of stop()", () => {
    const { session, rec, ended } = begin();
    session.stop();
    vi.advanceTimersByTime(END_GRACE_MS - 1);
    expect(ended()).toBe("not yet");
    vi.advanceTimersByTime(1);
    expect(ended()).toBeNull();
    expect(rec().aborts).toBe(1);
    expect(FakeRecognition.micOn()).toBe(false);
  });

  it("a browser that ends at once leaves no timer behind to abort it", () => {
    const { session, rec, onEnd } = begin();
    rec().stop = function (this: FakeRecognition) {
      this.stops += 1;
      this.end();
    };
    session.stop();
    expect(onEnd).toHaveBeenCalledTimes(1);
    vi.runAllTimers();
    expect(rec().aborts).toBe(0);
    expect(onEnd).toHaveBeenCalledTimes(1);
  });

  it("cancel() aborts at once and keeps nothing more", () => {
    const { session, rec, finals, onEnd } = begin("en-IN");
    rec().result([["I am", false]]);
    session.cancel();
    expect(rec().aborts).toBe(1);
    expect(FakeRecognition.micOn()).toBe(false);
    expect(onEnd).toHaveBeenCalledWith(null);
    // Late events of the aborted recognizer are not listened to.
    expect(rec().onresult).toBeNull();
    expect(rec().onend).toBeNull();
    expect(finals).toEqual([]);
    vi.runAllTimers();
    expect(onEnd).toHaveBeenCalledTimes(1);
    expect(rec().starts).toBe(1);
  });

  it.each<[string, DictationError]>([
    ["not-allowed", "permission"],
    ["service-not-allowed", "permission"],
    ["audio-capture", "audioCapture"],
    ["network", "network"],
    ["language-not-supported", "language"],
    ["bad-grammar", "other"],
  ])("the browser's %s error ends the dictation as %s, with no restart", (code, kind) => {
    const { rec, ended } = begin();
    rec().error(code);
    rec().end();
    expect(ended()).toBe(kind);
    expect(rec().starts).toBe(1);
    expect(FakeRecognition.micOn()).toBe(false);
  });

  it("an error the browser never ends is aborted after END_GRACE_MS", () => {
    const { rec, ended } = begin();
    rec().error("network");
    vi.advanceTimersByTime(END_GRACE_MS);
    expect(ended()).toBe("network");
    expect(rec().aborts).toBe(1);
  });

  it("the browser's own no-speech pause is not an error: it listens again", () => {
    const { rec, onEnd } = begin();
    rec().error("no-speech");
    rec().end();
    expect(onEnd).not.toHaveBeenCalled();
    expect(rec().starts).toBe(2);
  });

  it("'aborted' is our own stop, not an error", () => {
    const { session, rec, ended } = begin();
    session.stop();
    rec().error("aborted");
    rec().end();
    expect(ended()).toBeNull();
  });

  it("a browser that refuses to start ends the dictation as an error", () => {
    FakeRecognition.refuseStart = true;
    const { ended } = begin();
    expect(ended()).toBe("other");
  });

  it("only one dictation runs: a second start cancels the first", () => {
    const first = begin("en-IN");
    const second = begin("hi-IN");
    const [one, two] = FakeRecognition.instances;
    expect(one!.aborts).toBe(1);
    expect(first.ended()).toBeNull();
    expect(second.ended()).toBe("not yet");
    expect(FakeRecognition.instances.filter((r) => r.running)).toEqual([two]);
    expect(two!.lang).toBe("hi-IN");
    cancelDictation();
    expect(second.ended()).toBeNull();
    expect(FakeRecognition.micOn()).toBe(false);
  });

  it("nothing is left running after the end: no timer, no restart", () => {
    const { session, rec, onEnd } = begin();
    session.stop();
    rec().end();
    expect(vi.getTimerCount()).toBe(0);
    vi.runAllTimers();
    expect(onEnd).toHaveBeenCalledTimes(1);
    expect(FakeRecognition.instances).toHaveLength(1);
    expect(rec().starts).toBe(1);
  });
});
