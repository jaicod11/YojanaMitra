import { useCallback, useEffect, useRef, useState } from "react";

import {
  RECOGNITION_LANG,
  Session,
  recognitionConstructor,
  type DictationError,
} from "@/lib/dictation";
import type { Locale } from "@/lib/i18n";
import { stopReading } from "@/lib/read-aloud";

/** "listening" while the microphone is on; "stopped" once a dictation has
 * ended, until the next one starts. */
export type DictationStatus = "idle" | "listening" | "stopped";

export type Dictation = {
  /** False where the browser has no SpeechRecognition (and before the page
   * has run in the browser): then there is no microphone button. */
  supported: boolean;
  listening: boolean;
  status: DictationStatus;
  /** The words not final yet, shown on their own line. */
  interim: string;
  error: DictationError | null;
  /** The recognition language, e.g. "hi-IN". */
  lang: string;
  start: () => void;
  /** Stop, keeping any final words the browser still sends. */
  stop: () => void;
  /** Stop at once and keep nothing more: on submit and on a new search. */
  cancel: () => void;
  toggle: () => void;
};

/**
 * Voice input for one text box, in `locale`'s recognition language. Each
 * final transcript goes to onFinal, which adds it to the box; nothing is
 * ever submitted from here.
 *
 * The microphone is released (the recognition ended) on stop(), cancel(),
 * when the tab is hidden, when the language changes and when the box goes
 * away. Starting it stops any result card being read aloud, so the
 * microphone doesn't pick up the speakers.
 */
export function useDictation(locale: Locale, onFinal: (text: string) => void): Dictation {
  const [supported, setSupported] = useState(false);
  const [listening, setListening] = useState(false);
  const [status, setStatus] = useState<DictationStatus>("idle");
  const [interim, setInterim] = useState("");
  const [error, setError] = useState<DictationError | null>(null);
  const session = useRef<Session | null>(null);
  const onFinalRef = useRef(onFinal);
  onFinalRef.current = onFinal;
  const lang = RECOGNITION_LANG[locale];

  // Only in the browser, after the first render, so the server's HTML and
  // the first client render agree.
  useEffect(() => setSupported(recognitionConstructor() !== null), []);

  const start = useCallback(() => {
    const Ctor = recognitionConstructor();
    if (!Ctor) return;
    stopReading();
    session.current?.cancel();
    setError(null);
    setInterim("");
    const next = new Session(Ctor, lang, {
      onFinal: (text) => onFinalRef.current(text),
      onInterim: (text) => {
        if (session.current === next) setInterim(text);
      },
      onEnd: (endError) => {
        if (session.current !== next) return;
        session.current = null;
        setListening(false);
        setInterim("");
        setStatus("stopped");
        setError(endError);
      },
    });
    session.current = next;
    setListening(true);
    setStatus("listening");
    next.start();
  }, [lang]);

  const stop = useCallback(() => session.current?.stop(), []);
  const cancel = useCallback(() => session.current?.cancel(), []);
  const toggle = useCallback(() => (session.current ? stop() : start()), [start, stop]);

  // A hidden tab stops listening.
  useEffect(() => {
    const hidden = () => {
      if (document.visibilityState === "hidden") session.current?.stop();
    };
    document.addEventListener("visibilitychange", hidden);
    return () => document.removeEventListener("visibilitychange", hidden);
  }, []);

  // A new language, or the box going away, ends the dictation.
  useEffect(() => () => session.current?.cancel(), [lang]);

  return { supported, listening, status, interim, error, lang, start, stop, cancel, toggle };
}
