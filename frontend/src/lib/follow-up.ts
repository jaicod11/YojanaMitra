import type { MatchResponse } from "@/lib/scheme-matches";

/** Follow-up questions per search, at most; the API refuses a fourth answer. */
export const MAX_CLARIFY_ROUNDS = 3;

/** One reply, with the field its question asked about (null for the API's
 * own open question). Every reply so far goes with every request. */
export type Answer = { field: string | null; text: string };

export type FollowUp = {
  question: string;
  /** The field it asks about; sent back with the reply. */
  field: string | null;
  /** 1-based: "Question 2 of 3". */
  round: number;
  total: number;
};

/**
 * The question to show now, or null. The server already applies the same
 * rules; this keeps the page from showing a question it shouldn't, whatever
 * a response says:
 * - at most MAX_CLARIFY_ROUNDS, and none once the person chose to stop;
 * - never a field already asked;
 * - the API's own open question (no field) on the first round only.
 */
export function nextFollowUp(
  response: Pick<MatchResponse, "clarifying_question" | "clarifying_field"> | null,
  answers: readonly Answer[],
  stopped: boolean,
): FollowUp | null {
  const question = response?.clarifying_question;
  if (!question || stopped || answers.length >= MAX_CLARIFY_ROUNDS) return null;
  const field = response.clarifying_field;
  if (field === null && answers.length > 0) return null;
  if (field !== null && answers.some((answer) => answer.field === field)) return null;
  return { question, field, round: answers.length + 1, total: MAX_CLARIFY_ROUNDS };
}
