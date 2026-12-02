import { describe, expect, it } from "vitest";

import { toMatchResponse } from "@/lib/api";
import { MAX_CLARIFY_ROUNDS, nextFollowUp, type Answer } from "@/lib/follow-up";

function asking(field: string | null, question = "What is your age?") {
  return { clarifying_question: question, clarifying_field: field };
}

describe("nextFollowUp: the round counter", () => {
  it("allows three rounds", () => {
    expect(MAX_CLARIFY_ROUNDS).toBe(3);
  });

  it("counts the round from the answers so far", () => {
    const answered: Answer[] = [];
    for (const [round, field] of [
      [1, "age"],
      [2, "state"],
      [3, "annual_income_inr"],
    ] as const) {
      expect(nextFollowUp(asking(field), answered, false)).toEqual({
        question: "What is your age?",
        field,
        round,
        total: 3,
      });
      answered.push({ field, text: "an answer" });
    }
    // After the third answer, no question, whatever the server sends.
    expect(nextFollowUp(asking("caste_category"), answered, false)).toBeNull();
  });

  it("shows no question when the server sends none", () => {
    expect(
      nextFollowUp({ clarifying_question: null, clarifying_field: null }, [], false),
    ).toBeNull();
    expect(nextFollowUp(null, [], false)).toBeNull();
  });
});

describe("nextFollowUp: never the same field twice", () => {
  it("hides a question about a field already asked", () => {
    const answered: Answer[] = [{ field: "age", text: "I don't know" }];
    expect(nextFollowUp(asking("age"), answered, false)).toBeNull();
    expect(nextFollowUp(asking("state"), answered, false)?.round).toBe(2);
  });

  it("shows the server's open question (no field) on the first round only", () => {
    expect(nextFollowUp(asking(null, "How can we help?"), [], false)?.field).toBeNull();
    expect(nextFollowUp(asking(null), [{ field: null, text: "I am a farmer" }], false)).toBeNull();
  });
});

describe("nextFollowUp: Skip", () => {
  it("stops all further questions", () => {
    expect(nextFollowUp(asking("age"), [], true)).toBeNull();
    expect(nextFollowUp(asking("state"), [{ field: "age", text: "52" }], true)).toBeNull();
  });
});

describe("toMatchResponse: clarifying_field", () => {
  const payload = (extra: Record<string, unknown>) => ({
    profile_confidence: [],
    clarifying_question: "What is your age?",
    notice: null,
    results: [],
    ...extra,
  });

  it("keeps the field, and treats a missing or empty one as null", () => {
    expect(toMatchResponse(payload({ clarifying_field: "age" })).clarifying_field).toBe("age");
    expect(toMatchResponse(payload({})).clarifying_field).toBeNull();
    expect(toMatchResponse(payload({ clarifying_field: "" })).clarifying_field).toBeNull();
  });
});
