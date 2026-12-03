/**
 * "Listen" on a result card: the browser's speechSynthesis reads the card.
 *
 * - What is read, in order: the status label and the reason, in the language
 *   the results were searched in, then the scheme's name and its documents
 *   list with an English voice, because those are the corpus's English text
 *   (cardSegments). Each utterance carries its own lang.
 * - Voices load asynchronously (useVoices waits for "voiceschanged"). A
 *   search language with no voice on this device gets no Listen button:
 *   Hindi is never read with an English voice.
 * - One card reads at a time. Starting another, or stopReading(), cancels
 *   whatever is being read. The page calls stopReading() on a new search, a
 *   language switch, "Search again" and when the results go away.
 *
 * YojanaMitra stores and sends nothing here: the text is the card's own.
 * Some voices are online ones, though (Chrome's "Google …" voices), which
 * send the text to the browser's maker to be spoken; a voice on the device
 * is chosen first when there is one (voiceFor).
 */
import { useEffect, useState, useSyncExternalStore } from "react";

import { translate, type Locale } from "@/lib/i18n";
import type { SchemeMatch } from "@/lib/scheme-matches";

/** The lang each language's utterances carry when no voice says otherwise. */
export const SPEECH_LANG: Record<Locale, string> = { en: "en-IN", hi: "hi-IN", te: "te-IN" };

/** One utterance: its text and the language it is in. */
export type Segment = { text: string; locale: Locale };

/** What Listen reads for a card, in order. Empty parts are left out. */
export function cardSegments(
  scheme: Pick<SchemeMatch, "status" | "reason" | "scheme_name" | "documents">,
  resultsLocale: Locale,
): Segment[] {
  const documents = scheme.documents.map((d) => d.trim()).filter(Boolean);
  const segments: Segment[] = [
    { text: translate(resultsLocale, `status.${scheme.status}`), locale: resultsLocale },
    { text: scheme.reason.trim(), locale: resultsLocale },
    { text: scheme.scheme_name.trim(), locale: "en" },
    // One utterance, a pause between documents.
    { text: documents.join(". "), locale: "en" },
  ];
  return segments.filter((segment) => segment.text);
}

function normal(lang: string): string {
  return lang.replace("_", "-").toLowerCase();
}

/** The voice to read `locale` with: the Indian one when there is one (en-IN,
 * hi-IN, te-IN), else any voice of that language; null when the device has
 * none. Of equally good ones, a voice on the device comes before an online
 * one, which would send the text away to be spoken. */
export function voiceFor(
  voices: readonly SpeechSynthesisVoice[],
  locale: Locale,
): SpeechSynthesisVoice | null {
  const preferred = normal(SPEECH_LANG[locale]);
  const pick = (list: SpeechSynthesisVoice[]) =>
    list.find((voice) => voice.localService) ?? list[0] ?? null;
  return (
    pick(voices.filter((voice) => normal(voice.lang) === preferred)) ??
    pick(voices.filter((voice) => normal(voice.lang).split("-")[0] === locale))
  );
}

function synthesis(): SpeechSynthesis | null {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return null;
  if (typeof window.SpeechSynthesisUtterance === "undefined") return null;
  return window.speechSynthesis;
}

/** The device's voices, updated when they load; null where speechSynthesis
 * doesn't exist (and on the server). */
export function useVoices(): SpeechSynthesisVoice[] | null {
  const [voices, setVoices] = useState<SpeechSynthesisVoice[] | null>(null);
  useEffect(() => {
    const synth = synthesis();
    if (!synth) return undefined;
    const load = () => setVoices(synth.getVoices());
    load();
    synth.addEventListener("voiceschanged", load);
    return () => synth.removeEventListener("voiceschanged", load);
  }, []);
  return voices;
}

// -- Which card is reading: one value for the page ------------------------------

let reading: string | null = null;
// Bumped on every start and stop, so the events of a cancelled reading
// (browsers fire "end" or "error" for them) can't clear a newer one.
let generation = 0;
const listeners = new Set<() => void>();

function setReading(id: string | null): void {
  if (reading === id) return;
  reading = id;
  listeners.forEach((listener) => listener());
}

export function readingId(): string | null {
  return reading;
}

/** The id of the card being read now, or null. */
export function useReadingId(): string | null {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    readingId,
    () => null,
  );
}

/** Reads `segments` aloud as the card `id`, after stopping anything being
 * read. Each segment gets its language's voice and lang. */
export function readAloud(
  id: string,
  segments: readonly Segment[],
  voices: readonly SpeechSynthesisVoice[],
): void {
  const synth = synthesis();
  if (!synth || segments.length === 0) return;
  synth.cancel();
  const mine = ++generation;
  setReading(id);
  const done = () => {
    if (generation === mine) setReading(null);
  };
  // An error stops the rest of this card too.
  const failed = () => {
    if (generation !== mine) return;
    generation += 1;
    setReading(null);
    synth.cancel();
  };
  segments.forEach((segment, index) => {
    const utterance = new SpeechSynthesisUtterance(segment.text);
    const voice = voiceFor(voices, segment.locale);
    if (voice) utterance.voice = voice;
    utterance.lang = voice ? voice.lang.replace("_", "-") : SPEECH_LANG[segment.locale];
    if (index === segments.length - 1) utterance.onend = done;
    utterance.onerror = failed;
    synth.speak(utterance);
  });
}

/** Stops whatever is being read. */
export function stopReading(): void {
  generation += 1;
  setReading(null);
  synthesis()?.cancel();
}
