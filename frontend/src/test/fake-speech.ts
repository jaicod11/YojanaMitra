/**
 * Stand-ins for the browser's speech APIs, for tests only (jsdom has
 * neither). Nothing here touches a microphone, a speaker or the network.
 *
 * FakeRecognition records every instance and what was asked of it; a test
 * plays the browser's part with result(), error() and end(). FakeSynthesis
 * keeps the utterances it was given and plays them only when a test says so.
 */
import type { Recognition, RecognitionResultEvent } from "@/lib/dictation";

type Phrase = readonly [transcript: string, isFinal: boolean];

export class FakeRecognition implements Recognition {
  static instances: FakeRecognition[] = [];
  /** Like some browsers: a recognizer that has run won't start again. */
  static refuseRestart = false;
  /** Like a browser with no microphone access at all: start() throws. */
  static refuseStart = false;

  lang = "";
  continuous = false;
  interimResults = false;
  maxAlternatives = 0;
  onresult: ((event: RecognitionResultEvent) => void) | null = null;
  onerror: ((event: { error: string }) => void) | null = null;
  onend: (() => void) | null = null;

  starts = 0;
  stops = 0;
  aborts = 0;
  /** Whether the microphone is on: from start() until end() or abort(). */
  running = false;

  constructor() {
    FakeRecognition.instances.push(this);
  }

  start(): void {
    if (FakeRecognition.refuseStart) throw new Error("NotAllowedError");
    if (this.running) throw new Error("InvalidStateError: already started");
    if (FakeRecognition.refuseRestart && this.starts > 0) throw new Error("InvalidStateError");
    this.starts += 1;
    this.running = true;
  }

  /** A real browser ends a moment later; a test calls end() for that. */
  stop(): void {
    this.stops += 1;
  }

  abort(): void {
    this.aborts += 1;
    this.running = false;
  }

  // -- The browser's part --------------------------------------------------

  /** A result event: `phrases` are results[resultIndex...]; earlier
   * indexes hold `before` (already-sent finals). */
  result(phrases: readonly Phrase[], resultIndex = 0, before: readonly Phrase[] = []): void {
    const all = [...before, ...phrases].map(([transcript, isFinal]) =>
      Object.assign([{ transcript }], { isFinal }),
    );
    this.onresult?.({ resultIndex, results: all });
  }

  error(code: string): void {
    this.onerror?.({ error: code });
  }

  /** The browser has stopped (a pause, or after stop()): the mic is off. */
  end(): void {
    this.running = false;
    this.onend?.();
  }

  // -- For assertions -------------------------------------------------------

  static reset(): void {
    FakeRecognition.instances = [];
    FakeRecognition.refuseRestart = false;
    FakeRecognition.refuseStart = false;
  }

  static last(): FakeRecognition {
    const last = FakeRecognition.instances.at(-1);
    if (!last) throw new Error("No recognizer was created");
    return last;
  }

  /** Whether any recognizer still has the microphone. */
  static micOn(): boolean {
    return FakeRecognition.instances.some((r) => r.running);
  }
}

type RecognitionWindow = {
  SpeechRecognition?: unknown;
  webkitSpeechRecognition?: unknown;
};

/** Puts FakeRecognition on window under `name`. */
export function installRecognition(
  name: "SpeechRecognition" | "webkitSpeechRecognition" = "webkitSpeechRecognition",
): void {
  FakeRecognition.reset();
  (window as unknown as RecognitionWindow)[name] = FakeRecognition;
}

export function removeRecognition(): void {
  const w = window as unknown as RecognitionWindow;
  delete w.SpeechRecognition;
  delete w.webkitSpeechRecognition;
  FakeRecognition.reset();
}

// ---------------------------------------------------------------------------

export class FakeUtterance {
  lang = "";
  voice: SpeechSynthesisVoice | null = null;
  onend: (() => void) | null = null;
  onerror: (() => void) | null = null;
  constructor(public text: string) {}
}

export function fakeVoice(
  lang: string,
  name = `Voice ${lang}`,
  localService = true,
): SpeechSynthesisVoice {
  return { lang, name, voiceURI: name, localService, default: false } as SpeechSynthesisVoice;
}

export class FakeSynthesis extends EventTarget {
  voices: SpeechSynthesisVoice[] = [];
  /** Every utterance ever given to speak(), in order. */
  spoken: FakeUtterance[] = [];
  /** The ones not played or cancelled yet. */
  queue: FakeUtterance[] = [];
  cancels = 0;

  getVoices(): SpeechSynthesisVoice[] {
    return this.voices;
  }

  speak(utterance: FakeUtterance): void {
    this.spoken.push(utterance);
    this.queue.push(utterance);
  }

  cancel(): void {
    this.cancels += 1;
    this.queue = [];
  }

  /** The device's voices arrive, as they do a moment after the page loads. */
  loadVoices(voices: SpeechSynthesisVoice[]): void {
    this.voices = voices;
    this.dispatchEvent(new Event("voiceschanged"));
  }

  /** Plays every queued utterance to its end. */
  playAll(): void {
    while (this.queue.length > 0) this.queue.shift()!.onend?.();
  }

  /** The next queued utterance fails. */
  failNext(): void {
    this.queue.shift()?.onerror?.();
  }
}

type SynthesisWindow = {
  speechSynthesis?: unknown;
  SpeechSynthesisUtterance?: unknown;
};

export function installSynthesis(voices: SpeechSynthesisVoice[] = []): FakeSynthesis {
  const synth = new FakeSynthesis();
  synth.voices = voices;
  Object.defineProperty(window, "speechSynthesis", {
    value: synth,
    configurable: true,
    writable: true,
  });
  (window as unknown as SynthesisWindow).SpeechSynthesisUtterance = FakeUtterance;
  return synth;
}

export function removeSynthesis(): void {
  const w = window as unknown as SynthesisWindow;
  delete w.speechSynthesis;
  delete w.SpeechSynthesisUtterance;
}
