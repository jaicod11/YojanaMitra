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
};

export function checkLabel(field: string): string {
  return CHECK_LABELS[field] ?? field.replaceAll("_", " ");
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
