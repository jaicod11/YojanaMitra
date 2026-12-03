import { describe, expect, it } from "vitest";

import { ApiError, toMatchResponse, type ApiSchemeMatch } from "@/lib/api";
import { MOCK_RESPONSE } from "@/lib/mock-matches";

// toMatchResponse() is the one place the API's response (backend/app/main.py,
// MatchResponse) becomes the UI's shape. These tests pin what it promises: it
// rejects what it can't read, never changes a status, reason or condition, and
// only pairs lists and fills in defaults.

function apiScheme(overrides: Partial<ApiSchemeMatch> = {}): ApiSchemeMatch {
  return {
    slug: "fx-scheme",
    scheme_name: "Fixture Scheme",
    level: "central",
    status: "needs_checking",
    reason: "Your state matches; your income must still be confirmed.",
    matched_clause: "The applicant must be a resident of India.",
    unverified_conditions: [],
    unverified_verbatim: [],
    caveats: [],
    caveats_verbatim: [],
    requires_dependent_note: false,
    documents: [],
    apply_url: "https://www.myscheme.gov.in/schemes/fx-scheme",
    last_updated: "2024-03-28",
    source_url: "https://www.myscheme.gov.in/schemes/fx-scheme",
    ...overrides,
  };
}

function payload(results: unknown[], extra: Record<string, unknown> = {}): unknown {
  return { profile_confidence: [], clarifying_question: null, notice: null, results, ...extra };
}

function only(results: unknown[]) {
  const response = toMatchResponse(payload(results));
  expect(response.results).toHaveLength(1);
  const [first] = response.results;
  if (!first) throw new Error("no result");
  return first;
}

function rejection(input: unknown): ApiError {
  try {
    toMatchResponse(input);
  } catch (error) {
    expect(error).toBeInstanceOf(ApiError);
    return error as ApiError;
  }
  throw new Error("toMatchResponse accepted the input");
}

describe("toMatchResponse: statuses", () => {
  it.each(["eligible", "needs_checking", "not_eligible"])(
    "keeps the status %s unchanged",
    (status) => {
      expect(only([apiScheme({ status })]).status).toBe(status);
    },
  );

  it.each(["maybe", "Eligible", "needs checking", "", "ineligible"])(
    "rejects the unknown status %j rather than reinterpreting it",
    (status) => {
      const error = rejection(payload([apiScheme({ status })]));
      expect(error.kind).toBe("response");
      expect(error.message).toBe(`The server sent a result with an unknown status (${status}).`);
    },
  );

  it("rejects a result with no status, and one unknown status among valid ones", () => {
    const { status: _omitted, ...noStatus } = apiScheme();
    expect(rejection(payload([noStatus])).kind).toBe("response");
    expect(rejection(payload([apiScheme(), apiScheme({ status: "maybe" })])).kind).toBe("response");
  });

  it("rejects a response it can't read", () => {
    for (const input of [
      null,
      "text",
      [],
      {},
      { results: "none" },
      payload([{ status: "eligible" }]),
    ]) {
      expect(rejection(input).message).toBe("The server sent a response we couldn't read.");
    }
  });
});

describe("toMatchResponse: verbatim flags", () => {
  it("pairs each caveat with its own flag, in order", () => {
    const scheme = only([
      apiScheme({
        caveats: ["Must own the land.", "Must be under 60."],
        caveats_verbatim: [true, false],
        unverified_conditions: ["Must own the land.", "Must be under 60."],
        unverified_verbatim: [true, false],
      }),
    ]);
    expect(scheme.caveat_items).toEqual([
      { text: "Must own the land.", verbatim: true },
      { text: "Must be under 60.", verbatim: false },
    ]);
  });

  it("treats a missing or non-boolean flag as not verbatim, so the 'verify' note shows", () => {
    const scheme = only([
      apiScheme({
        caveats: ["A.", "B.", "C."],
        // A string "true" from a misbehaving server is not the boolean true.
        caveats_verbatim: [true, "true" as unknown as boolean],
      }),
    ]);
    expect(scheme.caveat_items.map((item) => item.verbatim)).toEqual([true, false, false]);
  });

  it("keeps the raw lists alongside the paired ones", () => {
    const scheme = only([apiScheme({ caveats: ["A."], caveats_verbatim: [true] })]);
    expect(scheme.caveats).toEqual(["A."]);
    expect(scheme.caveats_verbatim).toEqual([true]);
  });
});

describe("toMatchResponse: extra_items", () => {
  it("is unverified_conditions minus caveats, in order, without duplicates, each with its own flag", () => {
    const scheme = only([
      apiScheme({
        unverified_conditions: ["X.", "A.", "Y.", "X.", "B."],
        unverified_verbatim: [true, true, false, false, true],
        caveats: ["A.", "B."],
        caveats_verbatim: [true, true],
      }),
    ]);
    expect(scheme.extra_items).toEqual([
      { text: "X.", verbatim: true },
      { text: "Y.", verbatim: false },
    ]);
    expect(scheme.unverified_conditions).toEqual(["X.", "A.", "Y.", "X.", "B."]);
  });

  it("is empty when every unverified condition is a caveat", () => {
    const scheme = only([
      apiScheme({
        unverified_conditions: ["A."],
        unverified_verbatim: [true],
        caveats: ["A."],
        caveats_verbatim: [true],
      }),
    ]);
    expect(scheme.extra_items).toEqual([]);
  });
});

describe("toMatchResponse: defaults, never changes", () => {
  it("never changes the reason, clause or documents", () => {
    const original = apiScheme({ documents: ["Aadhaar Card", "Landholding papers"] });
    const scheme = only([original]);
    expect(scheme.reason).toBe(original.reason);
    expect(scheme.matched_clause).toBe(original.matched_clause);
    expect(scheme.documents).toEqual(original.documents);
  });

  it("fills in defaults for missing or odd fields", () => {
    const scheme = only([
      {
        slug: "fx-bare",
        status: "eligible",
        scheme_name: null,
        level: "district",
        requires_dependent_note: "yes",
        notice: 3,
      },
    ]);
    expect(scheme.scheme_name).toBe("fx-bare");
    expect(scheme.level).toBeNull();
    expect(scheme.requires_dependent_note).toBe(false);
    expect(scheme.reason).toBe("");
    expect([scheme.caveat_items, scheme.extra_items, scheme.documents]).toEqual([[], [], []]);
    expect([scheme.apply_url, scheme.last_updated, scheme.matched_clause]).toEqual([
      null,
      null,
      null,
    ]);
  });

  it("turns empty notice and question into null, and normalises profile fields", () => {
    const response = toMatchResponse(
      payload([], {
        notice: "  ",
        clarifying_question: "",
        profile_confidence: [
          { field: "age", value: 40, confidence: "high" },
          { field: "prior_benefit_schemes", value: ["PM-KISAN", 2], confidence: "certain" },
          { field: "family", value: { children: 2 }, confidence: null },
          "not an object",
        ],
      }),
    );
    expect(response.notice).toBeNull();
    expect(response.clarifying_question).toBeNull();
    // An older server sends no evidence or source: they default to none and "extracted".
    const defaults = { evidence: null, source: "extracted" };
    expect(response.profile_confidence).toEqual([
      { field: "age", value: 40, confidence: "high", ...defaults },
      { field: "prior_benefit_schemes", value: ["PM-KISAN", "2"], confidence: null, ...defaults },
      { field: "family", value: '{"children":2}', confidence: null, ...defaults },
    ]);
  });

  it("keeps a derived field's source, and reads any other source as extracted", () => {
    const response = toMatchResponse(
      payload([], {
        profile_confidence: [
          {
            field: "age",
            value: 39,
            confidence: "low",
            evidence: "DOB: 05/06/1987",
            source: "derived",
          },
          {
            field: "state",
            value: "Telangana",
            confidence: "high",
            evidence: null,
            source: "corrected",
          },
          {
            field: "gender",
            value: "female",
            confidence: "high",
            evidence: "I am a widow",
            source: "guessed",
          },
        ],
      }),
    );
    expect(response.profile_confidence.map((f) => [f.field, f.source, f.evidence])).toEqual([
      ["age", "derived", "DOB: 05/06/1987"],
      ["state", "corrected", null],
      ["gender", "extracted", "I am a widow"],
    ]);
  });

  it("reads the built-in mock, which has the API's raw shape", () => {
    const response = toMatchResponse(MOCK_RESPONSE);
    expect(response.results.map((scheme) => scheme.status)).toEqual([
      "eligible",
      "needs_checking",
      "not_eligible",
    ]);
    expect(response.results[0]?.extra_items).toEqual([
      { text: "All Persons who paid Income Tax in last assessment year", verbatim: true },
    ]);
  });
});
