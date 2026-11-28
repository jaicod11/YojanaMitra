/**
 * The profile fields a person can correct, and how the panel shows them.
 *
 * backend/app/corrections.py (EDITABLE) is the authority: the API answers 422
 * to any other field or value. tests/backend/test_corrections.py checks the
 * EDITABLE_FIELDS block below against it, so keep that block strict JSON
 * (double-quoted keys); the prettier-ignore stops a reformat from unquoting
 * them.
 */

// BEGIN EDITABLE_FIELDS
// prettier-ignore
export const EDITABLE_FIELDS = {
  "occupation": {"type": "text", "max_length": 80},
  "state": {"type": "enum", "values": ["Andaman and Nicobar Islands", "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chandigarh", "Chhattisgarh", "Dadra and Nagar Haveli and Daman and Diu", "Delhi", "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jammu and Kashmir", "Jharkhand", "Karnataka", "Kerala", "Ladakh", "Lakshadweep", "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Puducherry", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana", "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal"]},
  "age": {"type": "integer", "min": 1, "max": 119},
  "gender": {"type": "enum", "values": ["female", "male", "transgender"]},
  "annual_income_inr": {"type": "integer", "min": 0, "max": 1000000000},
  "land_acres": {"type": "number", "min": 0, "max": 100000},
  "caste_category": {"type": "enum", "values": ["SC", "ST", "OBC", "EWS", "General"]},
  "education_class": {"type": "integer", "min": 1, "max": 12},
  "education_stage": {"type": "enum", "values": ["school", "higher_secondary", "diploma", "undergraduate", "postgraduate", "doctoral"]},
  "residence": {"type": "enum", "values": ["rural", "urban"]},
  "marital_status": {"type": "enum", "values": ["married", "unmarried", "widowed", "divorced", "separated", "abandoned"]},
  "disability_percent": {"type": "integer", "min": 0, "max": 100},
  "is_minority": {"type": "boolean"},
  "bpl_household": {"type": "boolean"},
  "registered_construction_worker": {"type": "boolean"}
} as const;
// END EDITABLE_FIELDS

export type EditableField = keyof typeof EDITABLE_FIELDS;
/** A correction's value; null removes the field ("not given"). */
export type CorrectionValue = string | number | boolean | null;
export type Corrections = Partial<Record<EditableField, CorrectionValue>>;

export const EDITABLE_FIELD_NAMES = Object.keys(EDITABLE_FIELDS) as EditableField[];

export function isEditable(field: string): field is EditableField {
  return Object.prototype.hasOwnProperty.call(EDITABLE_FIELDS, field);
}

/** Labels for every profile field the API can return, editable or not. */
export const FIELD_LABELS: Record<string, string> = {
  occupation: "Work",
  state: "State",
  age: "Age",
  gender: "Gender",
  annual_income_inr: "Income per year (₹)",
  land_acres: "Land (acres)",
  caste_category: "Caste category",
  family: "Family",
  education_class: "School class",
  education_stage: "Level of study",
  residence: "Village or town",
  marital_status: "Marital status",
  disability_percent: "Disability (%)",
  is_minority: "Religious minority",
  bpl_household: "Below poverty line (BPL)",
  registered_construction_worker: "Registered with a construction workers' board",
  prior_benefit_schemes: "Schemes you already get",
  applying_for: "Asking for",
};

const OPTION_LABELS: Record<string, Record<string, string>> = {
  gender: { female: "Female", male: "Male", transgender: "Transgender" },
  caste_category: {
    SC: "Scheduled Caste (SC)",
    ST: "Scheduled Tribe (ST)",
    OBC: "Other Backward Class (OBC)",
    EWS: "Economically Weaker Section (EWS)",
    General: "General",
  },
  education_stage: {
    school: "School (class 1–10)",
    higher_secondary: "Class 11–12",
    diploma: "Diploma, ITI or polytechnic",
    undergraduate: "Undergraduate degree",
    postgraduate: "Postgraduate",
    doctoral: "PhD or doctoral",
  },
  residence: { rural: "Village (rural)", urban: "Town or city (urban)" },
  marital_status: {
    married: "Married",
    unmarried: "Unmarried",
    widowed: "Widowed",
    divorced: "Divorced",
    separated: "Separated",
    abandoned: "Abandoned",
  },
  applying_for: {
    self: "Yourself",
    child: "Your child",
    spouse: "Your spouse",
    parent: "Your parent",
    other: "Someone else",
  },
};

export function fieldLabel(field: string): string {
  return FIELD_LABELS[field] ?? field.replaceAll("_", " ");
}

/** The choices for an enum or yes/no field, as [value, label] pairs. */
export function fieldOptions(field: EditableField): [string, string][] {
  const spec = EDITABLE_FIELDS[field];
  if (spec.type === "boolean") {
    return [
      ["true", "Yes"],
      ["false", "No"],
    ];
  }
  if (spec.type !== "enum") return [];
  const labels = OPTION_LABELS[field] ?? {};
  return spec.values.map((value) => [value, labels[value] ?? value]);
}

/** A profile value as the panel shows it. */
export function displayValue(field: string, value: unknown): string {
  if (value === null || value === undefined) return "Not given";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (Array.isArray(value)) return value.join(", ");
  if (typeof value === "number") {
    return field === "annual_income_inr"
      ? `₹${value.toLocaleString("en-IN")}`
      : value.toLocaleString("en-IN");
  }
  if (typeof value === "string") {
    if (field === "family") return value.replaceAll("_", " ");
    return OPTION_LABELS[field]?.[value] ?? value;
  }
  return String(value);
}

/** A value as the text an editor starts from. */
export function draftOf(field: EditableField, value: unknown): string {
  if (value === null || value === undefined) {
    const options = fieldOptions(field);
    return options[0]?.[0] ?? "";
  }
  return String(value);
}

/** The editor's text as a correction value, or what is wrong with it. The
 * checks mirror the API's, so a bad value is caught here rather than as a 422. */
export function parseDraft(
  field: EditableField,
  raw: string,
): { value: CorrectionValue } | { error: string } {
  const spec = EDITABLE_FIELDS[field];
  const text = raw.trim();
  switch (spec.type) {
    case "text": {
      const value = text.replace(/\s+/g, " ").toLowerCase();
      if (!value) return { error: "Type something, or use Remove instead." };
      if (value.length > spec.max_length) {
        return { error: `Use at most ${spec.max_length} characters.` };
      }
      return { value };
    }
    case "enum":
      return (spec.values as readonly string[]).includes(text)
        ? { value: text }
        : { error: "Choose one of the options." };
    case "boolean":
      return text === "true" || text === "false"
        ? { value: text === "true" }
        : { error: "Choose Yes or No." };
    case "integer":
    case "number": {
      const value = Number(text);
      const whole = spec.type === "integer";
      if (!text || !Number.isFinite(value) || (whole && !Number.isInteger(value))) {
        return { error: whole ? "Enter a whole number." : "Enter a number." };
      }
      if (value < spec.min || value > spec.max) {
        return {
          error: `Enter a number from ${spec.min.toLocaleString("en-IN")} to ${spec.max.toLocaleString("en-IN")}.`,
        };
      }
      return { value };
    }
  }
}
