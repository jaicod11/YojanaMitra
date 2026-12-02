import table from "./income-basis.json";
import { LANGUAGE_CODES, type Language, type LanguageCode } from "@/lib/scheme-matches";

/** The follow-up field whose question shows the two income choices. */
export const INCOME_FIELD = "annual_income_inr";

export type IncomeBasis = "family" | "individual";
export const INCOME_BASES: readonly IncomeBasis[] = ["family", "individual"];

type Choice = { label: string; words: string };
type Entry = { legend: string } & Record<IncomeBasis, Choice>;

/**
 * Per search language: the label each choice shows, and the words it puts
 * into the answer. The matcher reads a reply's income basis from its words,
 * so tests/backend/test_income_basis.py checks every "words" against
 * matcher.py's basis reader. Typed here so a missing language fails the
 * typecheck.
 */
const BASIS: Record<LanguageCode, Entry> = table.languages;

export type BasisChoice = Choice & { basis: IncomeBasis };

/** The question over the choices, and the two choices, in the search's language. */
export function incomeBasisChoices(language: Language): { legend: string; choices: BasisChoice[] } {
  const entry = BASIS[LANGUAGE_CODES[language]];
  return {
    legend: entry.legend,
    choices: INCOME_BASES.map((basis) => ({ basis, ...entry[basis] })),
  };
}

function startsWithWords(text: string, words: string): boolean {
  return (
    text.startsWith(words) && (text.length === words.length || /\s/.test(text.charAt(words.length)))
  );
}

/** The choice whose words the answer starts with, or null (the person may
 * have deleted or changed them; then nothing is shown as chosen). */
export function chosenBasis(text: string, language: Language): IncomeBasis | null {
  const entry = BASIS[LANGUAGE_CODES[language]];
  const start = text.trimStart();
  return INCOME_BASES.find((basis) => startsWithWords(start, entry[basis].words)) ?? null;
}

/** The answer without a choice's words in front. */
export function withoutBasis(text: string, language: Language): string {
  const chosen = chosenBasis(text, language);
  const start = text.trimStart();
  if (!chosen) return start;
  return start.slice(BASIS[LANGUAGE_CODES[language]][chosen].words.length).trimStart();
}

/**
 * The answer with the chosen words in front, in place of the other choice's
 * words: "1.5 lakh" becomes "family income 1.5 lakh". An empty answer
 * becomes the words and a space, ready for the amount.
 */
export function withBasis(text: string, basis: IncomeBasis, language: Language): string {
  return `${BASIS[LANGUAGE_CODES[language]][basis].words} ${withoutBasis(text, language)}`;
}
