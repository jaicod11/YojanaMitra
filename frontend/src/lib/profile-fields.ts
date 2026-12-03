/**
 * The profile fields a person can correct, and how the panel shows them.
 *
 * backend/app/corrections.py (EDITABLE) is the authority: the API answers 422
 * to any other field or value. tests/backend/test_corrections.py checks the
 * EDITABLE_FIELDS block below against it, so keep that block strict JSON
 * (double-quoted keys); the prettier-ignore stops a reformat from unquoting
 * them.
 */

import { formatMoney, formatNumber, translate, type Locale } from "@/lib/i18n";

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

/** Every profile field the API can return, editable or not. Each has a label
 * in every language (i18n.ts, `field.<name>`); the typecheck fails otherwise. */
export const PROFILE_FIELDS = [
  "occupation",
  "state",
  "age",
  "gender",
  "annual_income_inr",
  "land_acres",
  "caste_category",
  "family",
  "education_class",
  "education_stage",
  "residence",
  "marital_status",
  "disability_percent",
  "is_minority",
  "bpl_household",
  "registered_construction_worker",
  "prior_benefit_schemes",
  "applying_for",
] as const;

export type ProfileField = (typeof PROFILE_FIELDS)[number];
// Every editable field is a profile field (a type error here otherwise).
const EDITABLE_ARE_PROFILE_FIELDS: readonly ProfileField[] = EDITABLE_FIELD_NAMES;
void EDITABLE_ARE_PROFILE_FIELDS;

export function isProfileField(field: string): field is ProfileField {
  return (PROFILE_FIELDS as readonly string[]).includes(field);
}

/** The values shown by a label rather than as they are (i18n.ts,
 * `option.<field>.<value>`). State names and free text are shown as the API
 * sends them. */
export const LABELLED_OPTIONS = {
  gender: EDITABLE_FIELDS.gender.values,
  caste_category: EDITABLE_FIELDS.caste_category.values,
  education_stage: EDITABLE_FIELDS.education_stage.values,
  residence: EDITABLE_FIELDS.residence.values,
  marital_status: EDITABLE_FIELDS.marital_status.values,
  applying_for: ["self", "child", "spouse", "parent", "other"],
} as const;

type LabelledField = keyof typeof LABELLED_OPTIONS;
export type OptionKey = {
  [F in LabelledField]: `option.${F}.${(typeof LABELLED_OPTIONS)[F][number]}`;
}[LabelledField];

function optionKey(field: string, value: string): OptionKey | null {
  if (!Object.prototype.hasOwnProperty.call(LABELLED_OPTIONS, field)) return null;
  const values: readonly string[] = LABELLED_OPTIONS[field as LabelledField];
  return values.includes(value) ? (`option.${field}.${value}` as OptionKey) : null;
}

export function fieldLabel(field: string, locale: Locale): string {
  return isProfileField(field) ? translate(locale, `field.${field}`) : field.replaceAll("_", " ");
}

/** The choices for an enum or yes/no field, as [value, label] pairs. */
export function fieldOptions(field: EditableField, locale: Locale): [string, string][] {
  const spec = EDITABLE_FIELDS[field];
  if (spec.type === "boolean") {
    return [
      ["true", translate(locale, "value.yes")],
      ["false", translate(locale, "value.no")],
    ];
  }
  if (spec.type !== "enum") return [];
  return spec.values.map((value) => {
    const key = optionKey(field, value);
    return [value, key ? translate(locale, key) : value];
  });
}

/** A profile value as the panel shows it. Numbers are in the Indian style
 * (1,50,000) with Latin digits, and income with ₹; display only. */
export function displayValue(field: string, value: unknown, locale: Locale): string {
  if (value === null || value === undefined) return translate(locale, "value.notGiven");
  if (typeof value === "boolean") return translate(locale, value ? "value.yes" : "value.no");
  if (Array.isArray(value)) return value.join(", ");
  if (typeof value === "number") {
    return field === "annual_income_inr" ? formatMoney(value) : formatNumber(value);
  }
  if (typeof value === "string") {
    const key = optionKey(field, value);
    if (key) return translate(locale, key);
    if (field === "family") return value.replaceAll("_", " ");
    return value;
  }
  return String(value);
}

/** "en" when displayValue() shows the API's own English words (a state, an
 * occupation, a family description, scheme names) rather than a label or a
 * number; null otherwise. */
export function valueLang(field: string, value: unknown): "en" | null {
  if (Array.isArray(value)) return "en";
  if (typeof value === "string" && optionKey(field, value) === null) return "en";
  return null;
}

/** A value as the text an editor starts from. */
export function draftOf(field: EditableField, value: unknown): string {
  if (value === null || value === undefined) {
    const spec = EDITABLE_FIELDS[field];
    if (spec.type === "boolean") return "true";
    return spec.type === "enum" ? (spec.values[0] ?? "") : "";
  }
  return String(value);
}

/** The editor's text as a correction value, or what is wrong with it, in the
 * UI language. The checks mirror the API's, so a bad value is caught here
 * rather than as a 422. */
export function parseDraft(
  field: EditableField,
  raw: string,
  locale: Locale,
): { value: CorrectionValue } | { error: string } {
  const spec = EDITABLE_FIELDS[field];
  const text = raw.trim();
  switch (spec.type) {
    case "text": {
      const value = text.replace(/\s+/g, " ").toLowerCase();
      if (!value) return { error: translate(locale, "validate.textEmpty") };
      if (value.length > spec.max_length) {
        return { error: translate(locale, "validate.textLong", { max: spec.max_length }) };
      }
      return { value };
    }
    case "enum":
      return (spec.values as readonly string[]).includes(text)
        ? { value: text }
        : { error: translate(locale, "validate.option") };
    case "boolean":
      return text === "true" || text === "false"
        ? { value: text === "true" }
        : { error: translate(locale, "validate.yesNo") };
    case "integer":
    case "number": {
      const value = Number(text);
      const whole = spec.type === "integer";
      if (!text || !Number.isFinite(value) || (whole && !Number.isInteger(value))) {
        return { error: translate(locale, whole ? "validate.whole" : "validate.number") };
      }
      if (value < spec.min || value > spec.max) {
        return { error: translate(locale, "validate.range", { min: spec.min, max: spec.max }) };
      }
      return { value };
    }
  }
}
