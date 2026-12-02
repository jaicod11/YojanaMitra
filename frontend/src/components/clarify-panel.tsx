import { useId, useRef, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import type { FollowUp } from "@/lib/follow-up";
import {
  INCOME_FIELD,
  chosenBasis,
  incomeBasisChoices,
  withBasis,
  withoutBasis,
  type IncomeBasis,
} from "@/lib/income-basis";
import { LANGUAGE_CODES, type Language } from "@/lib/scheme-matches";

type Props = {
  followUp: FollowUp;
  /** The language of the original search; the income choices are shown in it. */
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
 * before sending; what is sent is exactly what the box holds. */
export function ClarifyPanel({ followUp, language, answer, setAnswer, onAnswer, onSkip }: Props) {
  const answerId = useId();
  const answerBox = useRef<HTMLTextAreaElement>(null);
  const basis = followUp.field === INCOME_FIELD ? incomeBasisChoices(language) : null;
  const chosen = basis ? chosenBasis(answer, language) : null;
  // Only a choice's words, with nothing after them, is not an answer yet.
  const empty = !(basis ? withoutBasis(answer, language) : answer).trim();

  function choose(choice: IncomeBasis) {
    setAnswer(withBasis(answer, choice, language));
    answerBox.current?.focus();
  }

  return (
    <form
      onSubmit={onAnswer}
      className="mt-6 rounded-lg border border-primary/40 bg-card p-5 sm:p-6"
    >
      <p className="text-sm font-semibold text-primary">
        Question {followUp.round} of {followUp.total}
      </p>
      <label
        htmlFor={answerId}
        className="mt-2 block text-xl font-semibold leading-8 text-card-foreground"
      >
        {followUp.question}
      </label>
      {basis && (
        <fieldset className="mt-4" lang={LANGUAGE_CODES[language]}>
          <legend className="text-sm font-medium text-card-foreground">{basis.legend}</legend>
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
                {choice.label}
              </Button>
            ))}
          </div>
        </fieldset>
      )}
      <Textarea
        id={answerId}
        ref={answerBox}
        value={answer}
        onChange={(event) => setAnswer(event.target.value)}
        className="mt-4 min-h-24 bg-surface p-4 text-base"
      />
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <Button
          type="submit"
          variant="hero"
          className="min-h-11 min-w-11 px-6"
          aria-label="Send your answer and update results"
          disabled={empty}
        >
          Update results
        </Button>
        <Button
          type="button"
          variant="ghost"
          className="min-h-11 min-w-11"
          aria-label="Skip, and stop asking questions"
          onClick={onSkip}
        >
          Skip
        </Button>
        <p className="text-sm text-muted-foreground">
          Your answer is added to what you told us, and the results below are checked again.
        </p>
      </div>
    </form>
  );
}
