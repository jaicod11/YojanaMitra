import { describe, expect, it } from "vitest";

import { toMatchResponse, type ApiCheck, type ApiSchemeMatch } from "@/lib/api";
import { MOCK_RESPONSE } from "@/lib/mock-matches";

// "How we checked this": toMatchResponse() passes the API's checks through,
// in the server's order, and never lets them change anything else.

function apiScheme(overrides: Partial<ApiSchemeMatch> = {}): ApiSchemeMatch {
  return {
    slug: "fx-old-age-pension",
    scheme_name: "Old Age Pension",
    level: "central",
    status: "not_eligible",
    reason: "This scheme's income limit is ₹1,00,000; you said ₹1,50,000.",
    matched_clause: "The annual family income must not exceed Rs. 1,00,000.",
    unverified_conditions: [],
    unverified_verbatim: [],
    caveats: [],
    caveats_verbatim: [],
    requires_dependent_note: false,
    documents: [],
    apply_url: null,
    last_updated: "2024-03-28",
    source_url: null,
    ...overrides,
  };
}

const CHECKS: ApiCheck[] = [
  {
    field: "income",
    outcome: "fail",
    your_value: 150000,
    rule_text: "The annual family income must not exceed Rs. 1,00,000.",
    rule_verbatim: true,
    decisive: true,
  },
  {
    field: "state",
    outcome: "pass",
    your_value: null,
    rule_text: null,
    rule_verbatim: false,
    decisive: true,
  },
  {
    field: "not_availing_other_scheme",
    outcome: "unknown",
    your_value: null,
    rule_text: "The applicant must not be receiving any other pension.",
    rule_verbatim: true,
    decisive: false,
  },
];

function first(raw: unknown) {
  const [scheme] = toMatchResponse({
    profile_confidence: [],
    clarifying_question: null,
    notice: null,
    results: [raw],
  }).results;
  if (!scheme) throw new Error("no result");
  return scheme;
}

describe("toMatchResponse: checks", () => {
  it("keeps every check, in the server's order", () => {
    const scheme = first(apiScheme({ checks: CHECKS }));
    expect(scheme.checks).toEqual(CHECKS);
  });

  it("leaves every other field as it would be without checks", () => {
    const { checks: withChecks, ...rest } = first(apiScheme({ checks: CHECKS }));
    const { checks: none, ...without } = first(apiScheme());
    expect(withChecks).toHaveLength(3);
    expect(none).toEqual([]); // an older server sends no checks
    expect(rest).toEqual(without);
  });

  it("drops a check whose outcome it doesn't know, rather than reinterpreting it", () => {
    const scheme = first(
      apiScheme({
        checks: [{ ...CHECKS[0]!, outcome: "maybe" }, CHECKS[1]!, "not a check"] as ApiCheck[],
      }),
    );
    expect(scheme.checks.map((c) => c.field)).toEqual(["state"]);
  });

  it("a missing verbatim flag shows the verify note; a missing decisive flag counts as decisive", () => {
    const [check] = first(
      apiScheme({ checks: [{ field: "age", outcome: "pass" }] as ApiCheck[] }),
    ).checks;
    expect(check).toEqual({
      field: "age",
      outcome: "pass",
      your_value: null,
      rule_text: null,
      rule_verbatim: false,
      decisive: true,
    });
  });

  it("keeps a category's values, and nothing nested in them", () => {
    const [check] = first(
      apiScheme({
        checks: [
          {
            ...CHECKS[0]!,
            field: "category",
            your_value: { caste_category: "SC", is_minority: true, nested: { a: 1 } },
          },
        ],
      }),
    ).checks;
    expect(check?.your_value).toEqual({ caste_category: "SC", is_minority: true });
  });

  it("an empty rule text becomes null", () => {
    const [check] = first(apiScheme({ checks: [{ ...CHECKS[0]!, rule_text: "  " }] })).checks;
    expect(check?.rule_text).toBeNull();
  });

  it("the offline mock carries checks", () => {
    const response = toMatchResponse(MOCK_RESPONSE);
    expect(response.results.every((scheme) => scheme.checks.length > 0)).toBe(true);
  });

  it("keeps the row that says why a scheme needs checking, as sent", () => {
    const why: ApiCheck = {
      field: "stricter_limit",
      outcome: "unknown",
      your_value: "age: 60",
      rule_text: "Applicants must be between 18 and 59 years of age at the time of enrolment.",
      rule_verbatim: true,
      decisive: true,
    };
    const scheme = first(apiScheme({ status: "needs_checking", checks: [CHECKS[1]!, why] }));
    expect(scheme.checks).toEqual([CHECKS[1], why]);
  });

  it("the offline mock never shows a status its own checks contradict", () => {
    for (const scheme of toMatchResponse(MOCK_RESPONSE).results) {
      if (scheme.status === "needs_checking")
        expect(scheme.checks.some((c) => c.decisive && c.outcome !== "pass")).toBe(true);
      if (scheme.status === "not_eligible")
        expect(scheme.checks.some((c) => c.outcome === "fail")).toBe(true);
    }
  });
});
