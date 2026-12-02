import { describe, expect, it } from "vitest";

import table from "@/lib/income-basis.json";
import {
  INCOME_BASES,
  chosenBasis,
  incomeBasisChoices,
  withBasis,
  withoutBasis,
} from "@/lib/income-basis";
import { LANGUAGES } from "@/lib/scheme-matches";

describe("income basis choices", () => {
  it("every UI language has a legend and both choices, each with words", () => {
    for (const language of LANGUAGES) {
      const { legend, choices } = incomeBasisChoices(language);
      expect(legend.trim()).not.toBe("");
      expect(choices.map((c) => c.basis)).toEqual([...INCOME_BASES]);
      for (const c of choices) {
        expect(c.label.trim()).not.toBe("");
        expect(c.words.trim()).toBe(c.words);
        // A number in the words would stop the reply parsing as one amount.
        expect(c.words).not.toMatch(/[0-9०-९౦-౯]/);
      }
    }
  });

  it("uses the words the matcher reads (checked in Python by test_income_basis.py)", () => {
    expect(table.languages.en.family.words).toBe("family income");
    expect(table.languages.en.individual.words).toBe("my income");
    expect(table.languages.hi.family.words).toBe("परिवार की आय");
    expect(table.languages.hi.individual.words).toBe("मेरी आय");
    expect(table.languages.te.family.words).toBe("కుటుంబ ఆదాయం");
    expect(table.languages.te.individual.words).toBe("నా ఆదాయం");
  });

  it("puts the words in front of the amount", () => {
    expect(withBasis("1.5 lakh", "family", "English")).toBe("family income 1.5 lakh");
    expect(withBasis("  80,000", "individual", "English")).toBe("my income 80,000");
    expect(withBasis("", "family", "English")).toBe("family income ");
    expect(withBasis("१.५ लाख", "individual", "Hindi")).toBe("मेरी आय १.५ लाख");
    expect(withBasis("1.5 లక్ష", "family", "Telugu")).toBe("కుటుంబ ఆదాయం 1.5 లక్ష");
  });

  it("replaces the other choice's words, and doesn't repeat its own", () => {
    expect(withBasis("family income 1.5 lakh", "individual", "English")).toBe("my income 1.5 lakh");
    expect(withBasis("my income 1.5 lakh", "individual", "English")).toBe("my income 1.5 lakh");
    expect(withBasis("परिवार की आय 2 लाख", "individual", "Hindi")).toBe("मेरी आय 2 लाख");
  });

  it("reads which choice the answer starts with, and nothing else", () => {
    expect(chosenBasis("family income 1.5 lakh", "English")).toBe("family");
    expect(chosenBasis("my income", "English")).toBe("individual");
    expect(chosenBasis("1.5 lakh", "English")).toBeNull();
    // Words the person changed are no longer a choice, so none is shown as chosen.
    expect(chosenBasis("my own income 1.5 lakh", "English")).toBeNull();
    expect(chosenBasis("family incomes", "English")).toBeNull();
    expect(chosenBasis("నా ఆదాయం 80,000", "Telugu")).toBe("individual");
  });

  it("strips only the choice's words", () => {
    expect(withoutBasis("family income 1.5 lakh", "English")).toBe("1.5 lakh");
    expect(withoutBasis("family income ", "English")).toBe("");
    expect(withoutBasis("1.5 lakh", "English")).toBe("1.5 lakh");
  });
});
