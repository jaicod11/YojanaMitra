// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import {
  CheckList,
  NOT_DECISIVE_NOTE,
  NOT_VERBATIM_NOTE,
  NO_RULE_TEXT,
} from "@/components/check-list";
import { checkLabel, checkValueText } from "@/lib/checks";
import type { Check } from "@/lib/scheme-matches";

afterEach(cleanup);

const CHECKS: Check[] = [
  {
    field: "income",
    outcome: "fail",
    your_value: 150000,
    rule_text: "The annual family income must not exceed Rs. 1,00,000.",
    rule_verbatim: true,
    decisive: true,
  },
  {
    field: "age",
    outcome: "pass",
    your_value: 70,
    rule_text: "The applicant must be 60 years of age or above",
    rule_verbatim: false,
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

function rows() {
  return screen.getAllByRole("listitem");
}

describe("CheckList", () => {
  it("shows one row per check, in the order given", () => {
    render(<CheckList checks={CHECKS} />);
    expect(rows().map((row) => row.textContent?.split(" · ")[0])).toEqual([
      "Doesn't match",
      "Passed",
      "Passed",
      "Couldn't check",
    ]);
  });

  it("gives each outcome a word and an icon, never colour alone", () => {
    render(<CheckList checks={CHECKS} />);
    for (const row of rows()) {
      const icon = row.querySelector("svg");
      expect(icon?.getAttribute("aria-hidden")).toBe("true");
      expect(row.textContent).toMatch(/^(Passed|Doesn't match|Couldn't check) · /);
    }
    // Different shapes for different outcomes.
    const shapes = rows().map((row) => row.querySelector("svg")?.getAttribute("class"));
    expect(new Set([shapes[0], shapes[1], shapes[3]]).size).toBe(3);
  });

  it("shows the plain-language label, what the person said, and the rule quoted", () => {
    render(<CheckList checks={CHECKS} />);
    const income = rows()[0]!;
    expect(within(income).getByText("Income per year")).toBeTruthy();
    expect(within(income).getByText("You said: ₹1,50,000 a year")).toBeTruthy();
    expect(income.textContent).toContain(
      "“The annual family income must not exceed Rs. 1,00,000.”",
    );
    expect(income.textContent).not.toContain(NOT_VERBATIM_NOTE);
  });

  it("flags a rule that isn't word for word in the scheme's text", () => {
    render(<CheckList checks={CHECKS} />);
    expect(rows()[1]!.textContent).toContain(NOT_VERBATIM_NOTE);
  });

  it("says so when the scheme's text has no sentence for a check, and when the person didn't say", () => {
    render(<CheckList checks={CHECKS} />);
    const state = rows()[2]!;
    expect(within(state).getByText(NO_RULE_TEXT)).toBeTruthy();
    expect(within(state).getByText("You didn't say.")).toBeTruthy();
    expect(state.textContent).not.toContain("“");
  });

  it("makes a check that can't decide the result secondary, and says why in words", () => {
    render(<CheckList checks={CHECKS} />);
    const secondary = rows()[3]!;
    expect(secondary.getAttribute("data-decisive")).toBe("false");
    expect(secondary.className).toMatch(/\bopacity-75\b/);
    expect(within(secondary).getByText(NOT_DECISIVE_NOTE)).toBeTruthy();
    for (const row of rows().slice(0, 3)) {
      expect(row.getAttribute("data-decisive")).toBe("true");
      expect(row.textContent).not.toContain(NOT_DECISIVE_NOTE);
    }
  });
});

describe("check labels and values", () => {
  it("labels every condition the matcher checks in plain language", () => {
    for (const field of [
      "age",
      "income",
      "land",
      "education_class",
      "education_stage",
      "gender",
      "category",
      "residence",
      "marital_status",
      "state",
      "bpl_household",
      "registered_construction_worker",
      "occupation",
      "not_availing_other_scheme",
    ]) {
      expect(checkLabel(field)).not.toContain("_");
    }
  });

  it("writes each kind of value the way a person would", () => {
    expect(checkValueText("income", 80000)).toBe("₹80,000 a year");
    expect(checkValueText("land", 1)).toBe("1 acre");
    expect(checkValueText("land", 2.5)).toBe("2.5 acres");
    expect(checkValueText("age", 52)).toBe("52 years");
    expect(checkValueText("education_class", 10)).toBe("Class 10");
    expect(checkValueText("education_stage", "undergraduate")).toBe("Undergraduate degree");
    expect(checkValueText("bpl_household", true)).toBe("Yes");
    expect(checkValueText("state", "Telangana")).toBe("Telangana");
    expect(checkValueText("category", { caste_category: "SC", disability_percent: 45 })).toBe(
      "Scheduled Caste (SC); Disability: 45%",
    );
    expect(checkValueText("category", { is_minority: false })).toBe("Religious minority: No");
    expect(checkValueText("category", {})).toBeNull();
    expect(checkValueText("age", null)).toBeNull();
  });
});
