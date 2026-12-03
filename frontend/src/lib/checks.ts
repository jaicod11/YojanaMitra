import { formatNumber, translate, type Locale } from "@/lib/i18n";
import { displayValue, fieldLabel, isProfileField } from "@/lib/profile-fields";
import type { CheckValue } from "@/lib/scheme-matches";

/**
 * The matcher's condition names that are not profile fields, each with its
 * own label (i18n.ts, `check.<name>`). Every other condition is named after
 * the profile field it checks (age, state, gender, ...) and shows that
 * field's label, from the one list in profile-fields.ts.
 */
export const CHECK_ONLY_FIELDS = [
  "income",
  "land",
  "category",
  "not_availing_other_scheme",
  // The rows the API adds when a scheme needs checking but none of the
  // conditions above says why (main.status_check). Always "Couldn't check".
  "no_checkable_rules",
  "nothing_about_you",
  "registration_gate",
  "other_condition",
  "stricter_limit",
] as const;
export type CheckOnlyField = (typeof CHECK_ONLY_FIELDS)[number];

function isCheckOnly(field: string): field is CheckOnlyField {
  return (CHECK_ONLY_FIELDS as readonly string[]).includes(field);
}

/** Plain-language label for a condition the matcher checked. */
export function checkLabel(field: string, locale: Locale): string {
  if (isCheckOnly(field)) return translate(locale, `check.${field}`);
  if (isProfileField(field)) return fieldLabel(field, locale);
  return field.replaceAll("_", " ");
}

/** Rows that say why a scheme needs checking rather than check one thing
 * about the person. With no value, they have no "You said:" line; with no
 * rule text, no line about it either. */
const NO_VALUE_FIELDS = new Set(["no_checkable_rules", "nothing_about_you", "registration_gate"]);
const STATUS_FIELDS = new Set([...NO_VALUE_FIELDS, "other_condition", "stricter_limit"]);

/** false for a row that is about the scheme, not something the person said. */
export function asksAboutYou(field: string): boolean {
  return !NO_VALUE_FIELDS.has(field);
}

/** true for the row the API adds to say why a scheme needs checking. */
export function isStatusRow(field: string): boolean {
  return STATUS_FIELDS.has(field);
}

/** What the person said, as a check shows it after "You said:", in the UI
 * language; null when they didn't say. Numbers in the Indian style. */
export function checkValueText(field: string, value: CheckValue, locale: Locale): string | null {
  if (value === null) return null;
  if (typeof value === "number") {
    if (field === "income")
      return translate(locale, "value.perYear", {
        amount: displayValue("annual_income_inr", value, locale),
      });
    if (field === "land")
      return translate(locale, value === 1 ? "value.acre.one" : "value.acre.many", { n: value });
    if (field === "age")
      return translate(locale, value === 1 ? "value.year.one" : "value.year.many", { n: value });
    if (field === "education_class") return translate(locale, "value.class", { n: value });
  }
  if (typeof value === "object" && !Array.isArray(value)) {
    const parts: string[] = [];
    if (value["caste_category"] !== undefined)
      parts.push(displayValue("caste_category", value["caste_category"], locale));
    if (value["is_minority"] !== undefined)
      parts.push(
        translate(locale, "value.minority", {
          value: displayValue("is_minority", value["is_minority"], locale),
        }),
      );
    if (value["disability_percent"] !== undefined) {
      const percent = value["disability_percent"];
      parts.push(
        translate(locale, "value.disability", {
          n: typeof percent === "number" ? formatNumber(percent) : String(percent),
        }),
      );
    }
    return parts.length > 0 ? parts.join("; ") : null;
  }
  return displayValue(field, value, locale);
}
