/**
 * Speech to text in the browser (the Web Speech API's SpeechRecognition), for
 * the search box and the follow-up answer box.
 *
 * - The browser does the recognition: Chrome and Edge send the audio to
 *   their maker's speech service, Safari to Apple's. Nothing here stores
 *   audio or text: a final transcript only goes into the box, for the person
 *   to read, change and send themself. Nothing is ever submitted from here,
 *   because every search spends LLM quota and a transcript can be wrong.
 * - Recognition runs in the search's language (RECOGNITION_LANG), with
 *   interim results, which the page shows on their own line until they
 *   become final.
 * - A browser stops by itself at a pause. Until the person stops, the
 *   session starts it again, and nothing already captured is added twice.
 * - It stops after SILENCE_MS with nothing heard, after MAX_LISTEN_MS in
 *   all, and when the page says so (Stop, submit, a new search, the tab
 *   hidden, the box going away). Stopping ends the recognition, which
 *   releases the microphone.
 *
 * Where the API doesn't exist (Firefox), recognitionConstructor() is null and
 * the page shows no microphone button.
 */
import type { Locale } from "@/lib/i18n";

/** The recognition language for each search language. */
export const RECOGNITION_LANG: Record<Locale, string> = { en: "en-IN", hi: "hi-IN", te: "te-IN" };

/** Stop after this long with nothing heard. */
export const SILENCE_MS = 6_000;
/** Stop after this long in all, whatever is happening. */
export const MAX_LISTEN_MS = 120_000;
/** After asking the browser to stop, how long to wait for it to say it has
 * ended before aborting, so the microphone is never left on. */
export const END_GRACE_MS = 2_000;

/** The follow-up fields whose reply the backend reads as one number
 * (backend/app/answers.py NUMERIC_FIELDS). */
export const NUMERIC_FIELDS: ReadonlySet<string> = new Set([
  "age",
  "annual_income_inr",
  "land_acres",
  "disability_percent",
]);

/** What went wrong, as the page explains it. */
export type DictationError =
  "permission" | "noSpeech" | "audioCapture" | "network" | "language" | "other";

/** The kind of a SpeechRecognitionErrorEvent's `error`; null for "aborted",
 * which is our own stop. */
export function errorKind(code: string): DictationError | null {
  switch (code) {
    case "aborted":
      return null;
    case "not-allowed":
    case "service-not-allowed":
      return "permission";
    case "no-speech":
      return "noSpeech";
    case "audio-capture":
      return "audioCapture";
    case "network":
      return "network";
    case "language-not-supported":
      return "language";
    default:
      return "other";
  }
}

// -- The browser API, as much of it as is used here --------------------------------

type ResultList = ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }>;

export interface RecognitionResultEvent {
  resultIndex: number;
  results: ResultList;
}

export interface Recognition {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  onresult: ((event: RecognitionResultEvent) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}

export type RecognitionConstructor = new () => Recognition;

/** SpeechRecognition, or Chrome's and Safari's prefixed one; null where
 * there is neither (Firefox), and on the server. */
export function recognitionConstructor(): RecognitionConstructor | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as {
    SpeechRecognition?: RecognitionConstructor;
    webkitSpeechRecognition?: RecognitionConstructor;
  };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

// -- Text --------------------------------------------------------------------

/** The box's text with a transcript added at the end, one space between. */
export function appendTranscript(current: string, addition: string): string {
  const text = addition.trim();
  if (!text) return current;
  if (!current.trim()) return text;
  return /\s$/.test(current) ? current + text : `${current} ${text}`;
}

/** Whether the text has a digit: Latin, Devanagari or Telugu, all of which
 * the backend reads in a reply. */
export function hasDigit(text: string): boolean {
  return /[0-9०-९౦-౯]/.test(text);
}

/** What a final result adds to the text already captured: all of it, or
 * nothing when it repeats the last final, or only the new end when it
 * repeats the last final and goes on (some browsers resend what they
 * already gave, after a restart or as a growing phrase). */
export function newWords(lastFinal: string, final: string): string {
  const text = final.trim();
  const last = lastFinal.trim();
  if (!last) return text;
  const lower = text.toLowerCase();
  const lastLower = last.toLowerCase();
  if (lower === lastLower) return "";
  if (lower.startsWith(lastLower) && /^\s/.test(text.slice(last.length)))
    return text.slice(last.length).trim();
  return text;
}

// -- One dictation -------------------------------------------------------------

export type SessionHandlers = {
  /** New final words, to add to the box. */
  onFinal: (text: string) => void;
  /** The words not final yet, to show on their own line ("" for none). */
  onInterim: (text: string) => void;
  /** The session has ended for good. error is null for a normal stop. */
  onEnd: (error: DictationError | null) => void;
};

/** The session running now, so that starting another one, or reading a
 * result aloud, can stop it. */
let current: Session | null = null;

/** Stops whatever dictation is running, keeping no further text. */
export function cancelDictation(): void {
  current?.cancel();
}

/**
 * One dictation: from start() until it ends, across the browser's own
 * restarts. Not tied to React; useDictation drives it.
 */
export class Session {
  private recognition: Recognition | null = null;
  private wanted = false;
  private finished = false;
  private heard = false;
  private lastFinal = "";
  private committed = new Set<number>();
  private silenceTimer: ReturnType<typeof setTimeout> | undefined;
  private capTimer: ReturnType<typeof setTimeout> | undefined;
  private endTimer: ReturnType<typeof setTimeout> | undefined;
  private reason: DictationError | null = null;

  constructor(
    private readonly Ctor: RecognitionConstructor,
    private readonly lang: string,
    private readonly handlers: SessionHandlers,
  ) {}

  start(): void {
    if (current && current !== this) current.cancel();
    // The module keeps the running session, so another one, or Listen, can stop it.
    // eslint-disable-next-line @typescript-eslint/no-this-alias
    current = this;
    this.wanted = true;
    this.capTimer = setTimeout(() => this.stop(), MAX_LISTEN_MS);
    this.armSilence();
    if (!this.listen(this.create())) this.finish("other");
  }

  /** Stop listening. Final words the browser still sends are kept. */
  stop(): void {
    if (this.finished || !this.recognition) return;
    this.wanted = false;
    this.clearTimers();
    this.recognition.stop();
    this.awaitEnd();
  }

  /** Stop at once, keeping nothing more (submit, a new search, unmount). */
  cancel(): void {
    if (this.finished || !this.recognition) return;
    this.wanted = false;
    const recognition = this.recognition;
    this.finish(null);
    recognition.abort();
  }

  private create(): Recognition {
    const recognition = new this.Ctor();
    recognition.lang = this.lang;
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.maxAlternatives = 1;
    recognition.onresult = (event) => this.result(event);
    recognition.onerror = (event) => this.error(event.error);
    recognition.onend = () => this.ended();
    return recognition;
  }

  /** Starts `recognition`; false if the browser refused. */
  private listen(recognition: Recognition): boolean {
    this.recognition = recognition;
    try {
      recognition.start();
      return true;
    } catch {
      return false;
    }
  }

  /** The browser was asked to stop: give it END_GRACE_MS to end, then abort. */
  private awaitEnd(): void {
    clearTimeout(this.endTimer);
    if (this.finished) return;
    this.endTimer = setTimeout(() => {
      if (this.finished) return;
      const recognition = this.recognition;
      this.finish(this.reason);
      recognition?.abort();
    }, END_GRACE_MS);
  }

  private armSilence(): void {
    clearTimeout(this.silenceTimer);
    this.silenceTimer = setTimeout(() => {
      if (!this.heard) this.reason = "noSpeech";
      this.stop();
    }, SILENCE_MS);
  }

  private clearTimers(): void {
    clearTimeout(this.silenceTimer);
    clearTimeout(this.capTimer);
  }

  private result(event: RecognitionResultEvent): void {
    if (this.finished) return;
    if (this.wanted) this.armSilence();
    let interim = "";
    const added: string[] = [];
    for (let i = event.resultIndex; i < event.results.length; i += 1) {
      const result = event.results[i]!;
      const transcript = result[0]?.transcript ?? "";
      if (!result.isFinal) {
        interim += transcript;
        continue;
      }
      if (this.committed.has(i)) continue;
      this.committed.add(i);
      const words = newWords(this.lastFinal, transcript);
      if (transcript.trim()) this.lastFinal = transcript.trim();
      if (words) added.push(words);
    }
    if (added.length > 0) {
      this.heard = true;
      this.handlers.onFinal(added.join(" "));
    }
    if (interim.trim()) this.heard = true;
    this.handlers.onInterim(interim.trim());
  }

  private error(code: string): void {
    if (this.finished) return;
    const kind = errorKind(code);
    if (kind === null) return;
    if (kind === "noSpeech") {
      // The browser's own pause; ours (SILENCE_MS) decides when to stop.
      return;
    }
    this.reason = kind;
    this.wanted = false;
    this.clearTimers();
    this.awaitEnd();
  }

  private ended(): void {
    if (this.finished) return;
    this.handlers.onInterim("");
    if (this.wanted) {
      // The browser stopped at a pause: listen again. Result indexes start
      // over with the new run; lastFinal stays, so a repeat adds nothing.
      this.committed = new Set();
      if (this.listen(this.recognition!)) return;
      // Some browsers won't start the same object twice: a new one, then.
      this.detach(this.recognition!);
      if (this.listen(this.create())) return;
      this.reason = "other";
    }
    this.finish(this.reason);
  }

  private finish(error: DictationError | null): void {
    if (this.finished) return;
    this.finished = true;
    this.wanted = false;
    this.clearTimers();
    clearTimeout(this.endTimer);
    if (this.recognition) this.detach(this.recognition);
    if (current === this) current = null;
    this.handlers.onInterim("");
    this.handlers.onEnd(error);
  }

  private detach(recognition: Recognition): void {
    recognition.onresult = null;
    recognition.onerror = null;
    recognition.onend = null;
  }
}
