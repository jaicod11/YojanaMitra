import { Info } from "lucide-react";
import { useId, useRef, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { DictationNotes, MicButton } from "@/components/voice-input";
import { useDictation } from "@/hooks/use-dictation";
import { NUMERIC_FIELDS, appendTranscript, hasDigit } from "@/lib/dictation";
import type { FollowUp } from "@/lib/follow-up";
import {
  INCOME_FIELD,
  chosenBasis,
  incomeBasisChoices,
  withBasis,
  withoutBasis,
  type IncomeBasis,
} from "@/lib/income-basis";
import { useI18n } from "@/lib/i18n";
import { LANGUAGE_CODES, type Language } from "@/lib/scheme-matches";

type Props = {
  followUp: FollowUp;
  /** The language of the original search. The question is in it, and the
   * income choices put its words into the answer. */
  language: Language;
  answer: string;
  setAnswer: (value: string) => void;
  onAnswer: (event: FormEvent) => void;
  /** Stop asking follow-up questions for this search. */
  onSkip: () => void;
};

/** One follow-up question, "Question 2 of 3", with its answer box. "Skip"
 * stops the questions for the rest of this search.
 *
 * For the income question, two choices sit above the box: the whole
 * family's income or only the person's own. A choice puts its words into the
 * box ("family income 1.5 lakh"), where the person sees and can change them
 * before sending; what is sent is exactly what the box holds.
 *
 * The buttons' labels are in the UI language (i18n.ts, from
 * income-basis.json). The words they put in the box are always the original
 * search's, from income-basis.ts, because the matcher reads them in that
 * language.
 *
 * The microphone listens in the original search's language too, and only
 * fills the box. For a number question (age, income, land, disability), an
 * answer that came by voice and has no digit, such as "बावन", stays as it
 * is, with a hint to type the number: the backend reads a reply's number
 * from its digits, and nothing here turns words into numbers. A date by
 * voice is fine for age; the backend reads dates. */
export function ClarifyPanel({ followUp, language, answer, setAnswer, onAnswer, onSkip }: Props) {
  const { t } = useI18n();
  const searchLang = LANGUAGE_CODES[language];
  const answerId = useId();
  const answerBox = useRef<HTMLTextAreaElement>(null);
  const basis = followUp.field === INCOME_FIELD ? incomeBasisChoices(language) : null;
  const chosen = basis ? chosenBasis(answer, language) : null;
  // Only a choice's words, with nothing after them, is not an answer yet.
  const empty = !(basis ? withoutBasis(answer, language) : answer).trim();

  // The answer as it is now, for adding a transcript to it.
  const latest = useRef(answer);
  latest.current = answer;
  // The round whose answer came (at least partly) by voice.
  const [spokenRound, setSpokenRound] = useState<number | null>(null);
  const dictation = useDictation(searchLang, (text) => {
    latest.current = appendTranscript(latest.current, text);
    setAnswer(latest.current);
    setSpokenRound(followUp.round);
  });
  const numberHint =
    spokenRound === followUp.round &&
    followUp.field !== null &&
    NUMERIC_FIELDS.has(followUp.field) &&
    !empty &&
    !hasDigit(answer);

  function submit(event: FormEvent) {
    dictation.cancel();
    onAnswer(event);
  }

  function choose(choice: IncomeBasis) {
    setAnswer(withBasis(answer, choice, language));
    answerBox.current?.focus();
  }

  return (
    <form onSubmit={submit} className="mt-6 rounded-lg border border-primary/40 bg-card p-5 sm:p-6">
      <p className="text-sm font-semibold text-primary">
        {t("clarify.round", { round: followUp.round, total: followUp.total })}
      </p>
      <label
        htmlFor={answerId}
        lang={searchLang}
        className="mt-2 block text-xl font-semibold leading-8 text-card-foreground"
      >
        {followUp.question}
      </label>
      {basis && (
        <fieldset className="mt-4">
          <legend className="text-sm font-medium text-card-foreground">{t("income.legend")}</legend>
          <div className="mt-2 flex flex-wrap gap-3">
            {basis.choices.map((choice) => (
              <Button
                key={choice.basis}
                type="button"
                variant={chosen === choice.basis ? "default" : "outline"}
                aria-pressed={chosen === choice.basis}
                className="h-auto min-h-11 min-w-11 whitespace-normal px-4 py-2 text-left"
                onClick={() => choose(choice.basis)}
              >
                {t(`income.${choice.basis}`)}
              </Button>
            ))}
          </div>
        </fieldset>
      )}
      <div className="relative mt-4">
        <Textarea
          id={answerId}
          ref={answerBox}
          value={answer}
          onChange={(event) => setAnswer(event.target.value)}
          lang={searchLang}
          className={`min-h-24 bg-surface p-4 text-base ${dictation.supported ? "pr-14" : ""}`}
        />
        <MicButton dictation={dictation} className="absolute bottom-2 right-2" />
      </div>
      {numberHint && (
        <p className="mt-2 flex items-start gap-2 text-sm text-foreground">
          <Info className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden="true" />
          {t("speech.numberHint")}
        </p>
      )}
      <DictationNotes dictation={dictation} speechLocale={searchLang} />
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <Button
          type="submit"
          variant="hero"
          className="min-h-11 min-w-11 px-6"
          aria-label={t("clarify.sendAria")}
          disabled={empty}
        >
          {t("action.updateResults")}
        </Button>
        <Button
          type="button"
          variant="ghost"
          className="min-h-11 min-w-11"
          aria-label={t("clarify.skipAria")}
          onClick={onSkip}
        >
          {t("clarify.skip")}
        </Button>
        <p className="text-sm text-muted-foreground">{t("clarify.note")}</p>
      </div>
    </form>
  );
}
