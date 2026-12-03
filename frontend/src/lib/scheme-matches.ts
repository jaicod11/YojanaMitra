/**
 * Types the UI renders. They are produced from the API's response by
 * toMatchResponse() in ./api.ts, which is the only place the two shapes meet.
 */

/** The languages the UI offers, and the code the API expects for each. Every
 * request takes its language code from this table. */
export const LANGUAGE_CODES = {
  English: "en",
  Hindi: "hi",
  Telugu: "te",
} as const;

export type Language = keyof typeof LANGUAGE_CODES;
export type LanguageCode = (typeof LANGUAGE_CODES)[Language];
export const LANGUAGES = Object.keys(LANGUAGE_CODES) as Language[];
/** The language for each code: LANGUAGE_CODES the other way round. */
export const LANGUAGE_BY_CODE = Object.fromEntries(
  LANGUAGES.map((language) => [LANGUAGE_CODES[language], language]),
) as Record<LanguageCode, Language>;

export type Confidence = "high" | "medium" | "low";

export type ProfileConfidence = {
  field: string;
  /** null for a field the person removed ("not given"). */
  value: string | number | boolean | string[] | null;
  confidence: Confidence | null;
  /** The person's own words this field came from, or null (a corrected
   * field, or no span in their own text). */
  evidence: string | null;
  /** "corrected" when the person set or removed it; "derived" when the API
   * worked it out from their words (an age from their date of birth, with
   * the date as evidence). */
  source: "extracted" | "corrected" | "derived";
};

export type Status = "eligible" | "needs_checking" | "not_eligible";

/** One condition shown on a card. verbatim is false when the text is not found
 * word for word in the scheme's eligibility text. */
export type Condition = {
  text: string;
  verbatim: boolean;
};

export type CheckOutcome = "pass" | "fail" | "unknown";

/** A value the matcher compared: a profile value, or for "category" an
 * object of whichever of caste_category, is_minority and disability_percent
 * are known. */
export type CheckValue =
  string | number | boolean | string[] | Record<string, string | number | boolean> | null;

/** One typed condition the matcher checked ("How we checked this"). Display
 * only. */
export type Check = {
  /** The matcher's condition name (age, income, land, category, ...). */
  field: string;
  outcome: CheckOutcome;
  /** What the person said, as the matcher read it; null when not given. */
  your_value: CheckValue;
  /** The scheme's own words for this rule, or null when its record has none. */
  rule_text: string | null;
  /** false when rule_text is not found word for word in the scheme's text. */
  rule_verbatim: boolean;
  /** false for a condition that can't decide the result on its own. */
  decisive: boolean;
};

export type SchemeMatch = {
  slug: string;
  scheme_name: string;
  level: "central" | "state" | null;
  status: Status;
  reason: string;
  matched_clause: string | null;
  /** Every condition the matcher could not check, unfiltered. Kept for
   * completeness; cards render caveat_items and extra_items instead. */
  unverified_conditions: string[];
  unverified_verbatim: boolean[];
  caveats: string[];
  caveats_verbatim: boolean[];
  requires_dependent_note: boolean;
  /** caveats paired with their verbatim flags ("Conditions to check"). */
  caveat_items: Condition[];
  /** unverified_conditions not in caveats, in order, deduplicated, with their
   * verbatim flags ("Also noted for this scheme"). */
  extra_items: Condition[];
  /** Fails, then passes, then unknowns, as the API orders them. */
  checks: Check[];
  documents: string[];
  apply_url: string | null;
  last_updated: string | null;
  source_url: string | null;
};

export type MatchResponse = {
  profile_confidence: ProfileConfidence[];
  clarifying_question: string | null;
  /** The field the question asks about; null for the API's own open question. */
  clarifying_field: string | null;
  notice: string | null;
  results: SchemeMatch[];
};
