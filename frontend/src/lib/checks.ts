import { displayValue } from "@/lib/profile-fields";
import type { CheckOutcome, CheckValue } from "@/lib/scheme-matches";

/** The word each outcome shows next to its icon; never colour alone. */
export const OUTCOME_WORDS: Record<CheckOutcome, string> = {
  pass: "Passed",
  fail: "Doesn't match",
  unknown: "Couldn't check",
};

/** Plain-language labels for the matcher's condition names. */
const CHECK_LABELS: Record<string, string> = {
  age: "Age",
  income: "Income per year",
  land: "Land",
  education_class: "School class",
  education_stage: "Level of study",
  gender: "Gender",
  category: "Caste, minority or disability category",
  residence: "Village or town",
  marital_status: "Marital status",
  state: "State",
  bpl_household: "Below poverty line (BPL)",
  registered_construction_worker: "Registered with a construction workers' board",
  occupation: "Work",
  not_availing_other_scheme: "Not already getting a similar benefit",
  // The row the API adds when a scheme needs checking but none of the
  // conditions above says why (main.status_check). Always "Couldn't check".
  no_checkable_rules: "This scheme's rules couldn't be checked automatically",
  nothing_about_you: "Nothing about you could be checked automatically",
  registration_gate: "This scheme's own conditions, beyond board registration",
  other_condition: "Something you said may bear on a condition we couldn't check",
  stricter_limit: "A stricter limit in the scheme's own text",
};

export function checkLabel(field: string): string {
  return CHECK_LABELS[field] ?? field.replaceAll("_", " ");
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

function plural(n: number, one: string, many: string): string {
  return `${n.toLocaleString("en-IN")} ${n === 1 ? one : many}`;
}

/** What the person said, as a check shows it after "You said:"; null when
 * they didn't say. */
export function checkValueText(field: string, value: CheckValue): string | null {
  if (value === null) return null;
  if (typeof value === "number") {
    if (field === "income") return `${displayValue("annual_income_inr", value)} a year`;
    if (field === "land") return plural(value, "acre", "acres");
    if (field === "age") return plural(value, "year", "years");
    if (field === "education_class") return `Class ${value}`;
  }
  if (typeof value === "object" && !Array.isArray(value)) {
    const parts: string[] = [];
    if (value["caste_category"] !== undefined)
      parts.push(displayValue("caste_category", value["caste_category"]));
    if (value["is_minority"] !== undefined)
      parts.push(`Religious minority: ${displayValue("is_minority", value["is_minority"])}`);
    if (value["disability_percent"] !== undefined)
      parts.push(`Disability: ${value["disability_percent"]}%`);
    return parts.length > 0 ? parts.join("; ") : null;
  }
  return displayValue(field, value);
}
