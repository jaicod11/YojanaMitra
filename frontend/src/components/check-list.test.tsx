// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { CheckList } from "@/components/check-list";
import { checkLabel, checkValueText } from "@/lib/checks";
import { translate } from "@/lib/i18n";
import type { Check } from "@/lib/scheme-matches";

// Rendered outside an I18nProvider, the list is in English.
const NOT_VERBATIM_NOTE = translate("en", "note.notVerbatim");
const NO_RULE_TEXT = translate("en", "check.noRuleText");
const NOT_DECISIVE_NOTE = translate("en", "check.notDecisive");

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

// The row the API adds last when a scheme needs checking but no condition
// above says why: "Couldn't check", decisive.
function statusRow(field: string, your_value: string | null, rule_text: string | null): Check {
  return { field, outcome: "unknown", your_value, rule_text, rule_verbatim: true, decisive: true };
}

describe("the row that says why a scheme needs checking", () => {
  it("says what you said and quotes the condition it bears on", () => {
    const rule = "The farmer should have a bank account in their name.";
    render(
      <CheckList
        checks={[
          { ...CHECKS[1]!, rule_verbatim: true },
          statusRow("other_condition", "The bank account is in my wife's name.", rule),
        ]}
      />,
    );
    const row = rows()[1]!;
    expect(row.textContent).toMatch(
      /^Couldn't check · Something you said may bear on a condition we couldn't check/,
    );
    expect(within(row).getByText("You said: The bank account is in my wife's name.")).toBeTruthy();
    expect(row.textContent).toContain(`“${rule}”`);
    expect(row.getAttribute("data-decisive")).toBe("true");
    expect(row.textContent).not.toContain(NOT_DECISIVE_NOTE);
  });

  it("a stricter limit you didn't give a value for still says so", () => {
    render(
      <CheckList checks={[statusRow("stricter_limit", null, "Applicants must be 18 to 59.")]} />,
    );
    expect(within(rows()[0]!).getByText("You didn't say.")).toBeTruthy();
    expect(rows()[0]!.textContent).toContain("A stricter limit in the scheme's own text");
  });

  it("a row about the scheme, not about you, has no 'You said' line and no rule-text note", () => {
    render(
      <CheckList
        checks={[
          statusRow("nothing_about_you", null, null),
          statusRow("no_checkable_rules", null, null),
          statusRow(
            "registration_gate",
            null,
            "The worker must have been registered for one year.",
          ),
        ]}
      />,
    );
    const [nothing, unreadable, gate] = rows();
    expect(nothing!.textContent).toBe(
      "Couldn't check · Nothing about you could be checked automatically",
    );
    expect(unreadable!.textContent).toBe(
      "Couldn't check · This scheme's rules couldn't be checked automatically",
    );
    expect(gate!.textContent).toBe(
      "Couldn't check · This scheme's own conditions, beyond board registration" +
        "The scheme's rule: “The worker must have been registered for one year.”",
    );
  });

  it("an ordinary check with no rule text still says where it came from", () => {
    render(<CheckList checks={[CHECKS[2]!]} />);
    expect(within(rows()[0]!).getByText(NO_RULE_TEXT)).toBeTruthy();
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
      "no_checkable_rules",
      "nothing_about_you",
      "registration_gate",
      "other_condition",
      "stricter_limit",
    ]) {
      expect(checkLabel(field, "en")).not.toContain("_");
    }
  });

  it("writes each kind of value the way a person would", () => {
    expect(checkValueText("income", 80000, "en")).toBe("₹80,000 a year");
    expect(checkValueText("land", 1, "en")).toBe("1 acre");
    expect(checkValueText("land", 2.5, "en")).toBe("2.5 acres");
    expect(checkValueText("age", 52, "en")).toBe("52 years");
    expect(checkValueText("education_class", 10, "en")).toBe("Class 10");
    expect(checkValueText("education_stage", "undergraduate", "en")).toBe("Undergraduate degree");
    expect(checkValueText("bpl_household", true, "en")).toBe("Yes");
    expect(checkValueText("state", "Telangana", "en")).toBe("Telangana");
    expect(checkValueText("category", { caste_category: "SC", disability_percent: 45 }, "en")).toBe(
      "Scheduled Caste (SC); Disability: 45%",
    );
    expect(checkValueText("category", { is_minority: false }, "en")).toBe("Religious minority: No");
    expect(checkValueText("category", {}, "en")).toBeNull();
    expect(checkValueText("age", null, "en")).toBeNull();
  });
});
