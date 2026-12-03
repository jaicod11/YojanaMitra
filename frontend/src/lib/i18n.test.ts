import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

import { CHECK_ONLY_FIELDS, checkLabel, checkValueText } from "@/lib/checks";
import {
  LOCALES,
  MESSAGES,
  formatDate,
  formatMoney,
  formatNumber,
  translate,
  type MessageKey,
  type Translation,
} from "@/lib/i18n";
import incomeTable from "@/lib/income-basis.json";
import {
  EDITABLE_FIELD_NAMES,
  LABELLED_OPTIONS,
  PROFILE_FIELDS,
  displayValue,
  fieldLabel,
  fieldOptions,
  parseDraft,
} from "@/lib/profile-fields";

const KEYS = Object.keys(MESSAGES.en) as MessageKey[];
const placeholders = (text: string) => [...text.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();
const DEVANAGARI = /[ऀ-ॿ]/;
const TELUGU = /[ఀ-౿]/;
const NATIVE_DIGITS = /[०-९౦-౯]/; // ०-९, ౦-౯

describe("the catalogues", () => {
  it("has every key in all three languages, each a non-empty string", () => {
    expect(KEYS.length).toBeGreaterThan(150);
    for (const locale of LOCALES) {
      expect(Object.keys(MESSAGES[locale]).sort()).toEqual([...KEYS].sort());
      for (const key of KEYS) {
        expect(typeof MESSAGES[locale][key], `${locale} ${key}`).toBe("string");
        expect(MESSAGES[locale][key].trim(), `${locale} ${key}`).not.toBe("");
      }
    }
  });

  it("gives each language the same placeholders as English", () => {
    for (const key of KEYS) {
      for (const locale of ["hi", "te"] as const) {
        expect(placeholders(MESSAGES[locale][key]), `${locale} ${key}`).toEqual(
          placeholders(MESSAGES.en[key]),
        );
      }
    }
  });

  it("writes Hindi in Devanagari and Telugu in Telugu script, never just a copy of the English", () => {
    for (const key of KEYS) {
      expect(MESSAGES.hi[key], key).toMatch(DEVANAGARI);
      expect(MESSAGES.te[key], key).toMatch(TELUGU);
      expect(MESSAGES.hi[key], key).not.toBe(MESSAGES.en[key]);
      expect(MESSAGES.te[key], key).not.toBe(MESSAGES.en[key]);
    }
  });

  it("uses Latin digits everywhere", () => {
    for (const locale of LOCALES)
      for (const key of KEYS)
        expect(MESSAGES[locale][key], `${locale} ${key}`).not.toMatch(NATIVE_DIGITS);
  });

  it("labels every profile field, option and check-only condition from the shared lists", () => {
    for (const locale of LOCALES) {
      for (const field of PROFILE_FIELDS)
        expect(fieldLabel(field, locale)).toBe(MESSAGES[locale][`field.${field}`]);
      for (const [field, values] of Object.entries(LABELLED_OPTIONS))
        for (const value of values)
          expect(displayValue(field, value, locale)).toBe(
            MESSAGES[locale][`option.${field}.${value}` as MessageKey],
          );
      for (const field of CHECK_ONLY_FIELDS)
        expect(checkLabel(field, locale)).toBe(MESSAGES[locale][`check.${field}`]);
    }
    // A check named after a profile field shows that field's label: one list.
    expect(checkLabel("age", "hi")).toBe(MESSAGES.hi["field.age"]);
    expect(checkLabel("occupation", "te")).toBe(MESSAGES.te["field.occupation"]);
    // Every editable field is in the profile list.
    for (const field of EDITABLE_FIELD_NAMES) expect(PROFILE_FIELDS).toContain(field);
  });

  it("takes the income legend and labels from income-basis.json instead of copying them", () => {
    for (const locale of LOCALES) {
      const entry = incomeTable.languages[locale];
      expect(MESSAGES[locale]["income.legend"]).toBe(entry.legend);
      expect(MESSAGES[locale]["income.family"]).toBe(entry.family.label);
      expect(MESSAGES[locale]["income.individual"]).toBe(entry.individual.label);
    }
  });

  it("fills placeholders, and shows numbers in them Indian-style", () => {
    expect(translate("en", "results.found", { n: 1250000 })).toBe(
      "12,50,000 potential matches found",
    );
    expect(translate("hi", "clarify.round", { round: 2, total: 3 })).toBe("सवाल 2 (कुल 3 में से)");
    expect(
      translate("te", "results.searchAgain", { language: translate("te", "language.hi") }),
    ).toBe("హిందీలో ఫలితాలు కావాలంటే మళ్లీ వెతకండి");
  });

  it("makes a missing key or param a type error, not a blank", () => {
    // These lines only typecheck because each is an error; `npm run
    // typecheck` fails if any of them stops being one.
    // @ts-expect-error: no such key
    expect(() => translate("en", "no.such.key")).toThrow();
    // @ts-expect-error: "{n}" needs its param
    translate("en", "results.found");
    // @ts-expect-error: a translation must have every key
    const partial: Translation = { "page.title": "x" };
    expect(partial).toBeTruthy();
  });
});

describe("numbers, money and dates: Indian style, Latin digits, display only", () => {
  it("groups in lakhs and crores", () => {
    expect(formatNumber(150000)).toBe("1,50,000");
    expect(formatNumber(10000000)).toBe("1,00,00,000");
    expect(formatNumber(999)).toBe("999");
    expect(formatNumber(2.5)).toBe("2.5");
    expect(formatMoney(150000)).toBe("₹1,50,000");
    expect(formatMoney(0)).toBe("₹0");
  });

  it("shows the same digits in all three languages", () => {
    for (const locale of LOCALES) {
      expect(displayValue("annual_income_inr", 150000, locale)).toBe("₹1,50,000");
      expect(displayValue("land_acres", 1234.5, locale)).toBe("1,234.5");
      expect(checkValueText("income", 80000, locale)).toContain("₹80,000");
      expect(checkValueText("land", 100000, locale)).toContain("1,00,000");
    }
    expect(checkValueText("income", 80000, "hi")).toBe("₹80,000 सालाना");
    expect(checkValueText("income", 80000, "te")).toBe("సంవత్సరానికి ₹80,000");
    expect(parseDraft("annual_income_inr", "-1", "hi")).toEqual({
      error: "0 से 1,00,00,00,000 के बीच की संख्या लिखें।",
    });
  });

  it("formats a date with the language's month name and Latin digits", () => {
    expect(formatDate("2024-03-28", "en")).toBe("28 March 2024");
    expect(formatDate("2024-03-28", "hi")).toMatch(/^28 मार्च 2024$/);
    expect(formatDate("2024-03-28", "te")).toMatch(/^28 మార్చి,? 2024$/); // ICU may add a comma
    expect(formatDate(null, "hi")).toBeNull();
    expect(formatDate("not a date", "te")).toBe("not a date");
  });

  it("changes only how a value looks, never the value", () => {
    expect(parseDraft("annual_income_inr", "150000", "hi")).toEqual({ value: 150000 });
    expect(parseDraft("gender", "female", "te")).toEqual({ value: "female" });
    for (const locale of LOCALES)
      expect(fieldOptions("gender", locale).map(([value]) => value)).toEqual([
        "female",
        "male",
        "transgender",
      ]);
  });
});

describe("docs/TRANSLATIONS_REVIEW.md", () => {
  const doc = readFileSync(
    fileURLToPath(new URL("../../../docs/TRANSLATIONS_REVIEW.md", import.meta.url)),
    "utf8",
  );
  const rows = new Map(
    doc
      .split("\n")
      .filter((line) => line.startsWith("| `"))
      .map((line) => line.slice(2, -2).split(" | "))
      // The string tables have five columns; the notes table above them two.
      .filter((cells) => cells.length === 5)
      .map((cells) => [cells[0]!.replaceAll("`", ""), cells.slice(1)] as const),
  );

  it("lists every key once, with today's English, Hindi and Telugu", () => {
    for (const key of KEYS) {
      const row = rows.get(key);
      expect(row?.slice(0, 3), key).toEqual([MESSAGES.en[key], MESSAGES.hi[key], MESSAGES.te[key]]);
      expect(["no", "yes"], key).toContain(row?.[3]);
    }
    expect(
      [...rows.keys()].filter(
        (key) => !KEYS.includes(key as MessageKey) && !key.startsWith("backend."),
      ),
    ).toEqual([]);
  });
});
