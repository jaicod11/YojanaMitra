import { MOCK_RESPONSE } from "@/lib/mock-matches";
import type { Answer } from "@/lib/follow-up";
import type { Corrections } from "@/lib/profile-fields";
import {
  LANGUAGE_CODES,
  type Check,
  type CheckOutcome,
  type CheckValue,
  type Condition,
  type Confidence,
  type Language,
  type MatchResponse,
  type ProfileConfidence,
  type SchemeMatch,
  type Status,
} from "@/lib/scheme-matches";

/** The default for VITE_REQUEST_TIMEOUT_MS. */
export const DEFAULT_REQUEST_TIMEOUT_MS = 120_000;

/** VITE_REQUEST_TIMEOUT_MS read as milliseconds: a whole number of at least
 * 1000, or else the default. */
export function requestTimeoutMs(raw: string | undefined): number {
  const value = Number((raw ?? "").trim());
  return Number.isInteger(value) && value >= 1000 ? value : DEFAULT_REQUEST_TIMEOUT_MS;
}

/** Longest a /match request may take before it is abandoned. The first
 * request for a new description makes several model calls on the server.
 * Set at build time with VITE_REQUEST_TIMEOUT_MS (default 120000). The
 * server's SINGLE_FLIGHT_WAIT_S should be at least this, in seconds, so a
 * "Try again" after a timeout waits for the first run instead of making a
 * second. Also the longest the page waits for a server that is starting up
 * (see waitForServer). */
export const REQUEST_TIMEOUT_MS = requestTimeoutMs(import.meta.env.VITE_REQUEST_TIMEOUT_MS);

/** While the server is starting up, /health is asked this often, and each
 * time given this long to answer. */
export const HEALTH_POLL_MS = 5_000;
export const HEALTH_TIMEOUT_MS = 5_000;

// ---------------------------------------------------------------------------
// The API's response as it arrives (backend/app/main.py, MatchResponse)
// ---------------------------------------------------------------------------

export type ApiProfileField = {
  field: string;
  value: unknown;
  confidence: string | null;
  /** Added with corrections; an older server leaves them out. */
  evidence?: string | null;
  source?: string;
};

export type ApiCheck = {
  field: string;
  outcome: string;
  your_value: unknown;
  rule_text: string | null;
  rule_verbatim: boolean;
  decisive: boolean;
};

export type ApiSchemeMatch = {
  slug: string;
  scheme_name: string | null;
  level: string | null;
  status: string;
  reason: string;
  matched_clause: string | null;
  unverified_conditions: string[];
  unverified_verbatim: boolean[];
  caveats: string[];
  caveats_verbatim: boolean[];
  requires_dependent_note: boolean;
  documents: string[];
  apply_url: string | null;
  last_updated: string | null;
  source_url: string | null;
  /** Added with "How we checked this"; an older server leaves it out. */
  checks?: ApiCheck[];
};

export type ApiMatchResponse = {
  profile_confidence: ApiProfileField[];
  clarifying_question: string | null;
  /** Added with follow-ups; an older server leaves it out. */
  clarifying_field?: string | null;
  notice: string | null;
  results: ApiSchemeMatch[];
};

// ---------------------------------------------------------------------------
// Errors
// ---------------------------------------------------------------------------

export type ApiErrorKind =
  | "network"
  | "timeout"
  | "http"
  | "response"
  | "config"
  // The server's limits for a public URL (backend/app/limits.py):
  | "busy" // 503: as many searches as it runs at once are running
  | "rateMinute" // 429: too many searches from this connection in a minute
  | "rateDay" // 429: this connection's searches for today are used up
  | "dailyCap"; // 429: the whole service's new searches for today are used up

/** A failed /match call. kind says what failed, so the UI can say so in the
 * person's language (i18n.ts, `error.<kind>.*`); message is the English
 * text, for logs and tests. detail is the server's own words for an HTTP
 * error, when it sent any; the UI shows them as they are, in English. None
 * of these contains what the person typed. */
export class ApiError extends Error {
  readonly kind: ApiErrorKind;
  readonly status: number | null;
  readonly detail: string | null;

  constructor(
    kind: ApiErrorKind,
    message: string,
    status: number | null = null,
    detail: string | null = null,
  ) {
    super(message);
    this.name = "ApiError";
    this.kind = kind;
    this.status = status;
    this.detail = detail;
  }
}

/** A limit refusal's "reason" (backend/app/limits.py) and the kind the UI
 * explains it with. A Map, so a reason such as "constructor" is never found. */
const LIMIT_KINDS = new Map<string, ApiErrorKind>([
  ["busy", "busy"],
  ["minute", "rateMinute"],
  ["day", "rateDay"],
  ["cap", "dailyCap"],
]);

const LIMIT_MESSAGES: Partial<Record<ApiErrorKind, string>> = {
  busy: "The server is busy with other searches. Please try again in a minute.",
  rateMinute: "Too many searches from this connection in the last minute. Please wait a minute.",
  rateDay: "This connection has reached today's limit of searches. Please try again tomorrow.",
  dailyCap: "Today's new searches are used up on this free service. Please try again tomorrow.",
};

/** The kind for a 429 or 503 the server's limits sent ({"detail", "reason"}),
 * or null for any other error (a proxy's 503 has no reason). */
export function limitKind(status: number, text: string): ApiErrorKind | null {
  if (status !== 429 && status !== 503) return null;
  try {
    const parsed: unknown = JSON.parse(text);
    const reason = isRecord(parsed) ? parsed["reason"] : null;
    return typeof reason === "string" ? (LIMIT_KINDS.get(reason) ?? null) : null;
  } catch {
    return null;
  }
}

// ---------------------------------------------------------------------------
// Is the server up?
// ---------------------------------------------------------------------------

/** Whether /health has answered (or a /match has) since the page loaded, or
 * since a request last failed to reach the server. */
let serverReady = false;

/** For tests: forget that the server has answered. */
export function resetServerReady(): void {
  serverReady = false;
}

/** True while waitForServer is waiting for a server that hasn't answered
 * /health yet; the page reads it with useSyncExternalStore. */
let startingUp = false;
const startingUpListeners = new Set<() => void>();

export function isServerStartingUp(): boolean {
  return startingUp;
}

export function subscribeServerStartingUp(listener: () => void): () => void {
  startingUpListeners.add(listener);
  return () => startingUpListeners.delete(listener);
}

/** Set by waitForServer; exported for tests. */
export function setServerStartingUp(value: boolean): void {
  if (startingUp === value) return;
  startingUp = value;
  startingUpListeners.forEach((listener) => listener());
}

async function healthOk(base: string): Promise<boolean> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), HEALTH_TIMEOUT_MS);
  try {
    const response = await fetch(`${base}/health`, { signal: controller.signal });
    if (!response.ok) return false;
    const body: unknown = await response.json();
    return isRecord(body) && body["status"] === "ok";
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}

/**
 * Before the first request (and after one that couldn't reach the server):
 * asks GET /health. The server takes no request until bge-m3 and the index
 * are loaded, which takes a while after a restart. If /health doesn't
 * answer, isServerStartingUp() turns true, so the page can say the server
 * is starting, and /health is asked every HEALTH_POLL_MS until it answers
 * or REQUEST_TIMEOUT_MS has passed. Then the request goes ahead either way;
 * if the server is still down, it fails as it would have.
 */
export async function waitForServer(base: string): Promise<void> {
  if (serverReady) return;
  if (await healthOk(base)) {
    serverReady = true;
    return;
  }
  setServerStartingUp(true);
  try {
    const deadline = Date.now() + REQUEST_TIMEOUT_MS;
    while (Date.now() < deadline) {
      await new Promise((resolve) => setTimeout(resolve, HEALTH_POLL_MS));
      if (await healthOk(base)) {
        serverReady = true;
        return;
      }
    }
  } finally {
    setServerStartingUp(false);
  }
}

// ---------------------------------------------------------------------------
// Request
// ---------------------------------------------------------------------------

/** The JSON body of a POST /match request. */
export type MatchRequestBody = {
  query: string;
  language: string;
  answers?: Answer[];
  corrections?: Corrections;
};

/** The request body: the original description, its language, every
 * follow-up answer so far (each with the field it answers) and every
 * correction so far. Empty ones are left out, so a request with neither is
 * what it was before they existed. */
export function matchRequestBody(
  query: string,
  language: Language,
  answers?: readonly Answer[],
  corrections?: Corrections,
): MatchRequestBody {
  const body: MatchRequestBody = { query, language: LANGUAGE_CODES[language] };
  const sent = (answers ?? [])
    .map((answer) => ({ field: answer.field, text: answer.text.trim() }))
    .filter((answer) => answer.text);
  if (sent.length > 0) {
    body.answers = sent;
  }
  if (corrections && Object.keys(corrections).length > 0) {
    body.corrections = corrections;
  }
  return body;
}

/**
 * POST /match. answers are the person's replies to follow-up questions, all
 * of them so far, each with the field it answers; the query stays the
 * original description, and the server combines them. corrections are the
 * person's fixes to what was understood, all of them so far ({field: value};
 * null removes a field). With VITE_USE_MOCK=true the built-in mock is
 * returned instead.
 *
 * The first request checks the server is up (waitForServer).
 */
export async function fetchMatches(
  query: string,
  language: Language,
  answers?: readonly Answer[],
  corrections?: Corrections,
): Promise<MatchResponse> {
  if (import.meta.env.VITE_USE_MOCK === "true") {
    await new Promise((resolve) => setTimeout(resolve, 1100));
    return toMatchResponse(MOCK_RESPONSE);
  }

  const base = (import.meta.env.VITE_API_BASE_URL ?? "").trim().replace(/\/+$/, "");
  if (!base) {
    throw new ApiError("config", "This app is not connected to a server: VITE_API_BASE_URL is not set.");
  }

  const body = matchRequestBody(query, language, answers, corrections);
  await waitForServer(base);

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  let response: Response;
  let text: string;
  try {
    response = await fetch(`${base}/match`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: controller.signal,
    });
    text = await response.text();
  } catch {
    if (controller.signal.aborted) {
      throw new ApiError(
        "timeout",
        `The server did not answer within ${REQUEST_TIMEOUT_MS / 1000} seconds. It may be busy; please try again.`,
      );
    }
    // fetch() rejects without a response: the server is down or unreachable,
    // the connection dropped, or the browser blocked the request (CORS).
    // The next request checks /health again first.
    serverReady = false;
    throw new ApiError("network", "We couldn't reach the YojanaMitra server. It may be offline, or your connection may have dropped.");
  } finally {
    clearTimeout(timer);
  }

  serverReady = true;
  if (!response.ok) {
    const limit = limitKind(response.status, text);
    if (limit) {
      // The page explains it in its own words, in the UI language; the
      // server's detail says the same in the search's language.
      throw new ApiError(limit, LIMIT_MESSAGES[limit] ?? "", response.status);
    }
    const detail = errorDetail(text);
    throw new ApiError(
      "http",
      detail ?? "Something went wrong. Please try again.",
      response.status,
      detail,
    );
  }
  let payload: unknown;
  try {
    payload = JSON.parse(text);
  } catch {
    throw new ApiError("response", "The server sent a response we couldn't read.", response.status);
  }
  return toMatchResponse(payload);
}

/** FastAPI's error body: {"detail": "..."} or, for invalid input,
 * {"detail": [{"msg": "...", ...}, ...]}. */
function errorDetail(text: string): string | null {
  try {
    const parsed: unknown = JSON.parse(text);
    if (!isRecord(parsed)) return null;
    const detail = parsed["detail"];
    if (typeof detail === "string" && detail.trim()) return detail.trim();
    if (Array.isArray(detail)) {
      const messages = detail
        .map((item) => (isRecord(item) && typeof item["msg"] === "string" ? item["msg"] : null))
        .filter((msg): msg is string => Boolean(msg));
      return messages.length ? messages.join("; ") : null;
    }
  } catch {
    // not JSON (a plain-text 500, for example)
  }
  return null;
}

// ---------------------------------------------------------------------------
// Adapter: the one place the API's shape is turned into the UI's
// ---------------------------------------------------------------------------

const STATUSES: readonly Status[] = ["eligible", "needs_checking", "not_eligible"];
const CONFIDENCES: readonly Confidence[] = ["high", "medium", "low"];
const OUTCOMES: readonly CheckOutcome[] = ["pass", "fail", "unknown"];

/**
 * Checks the response's shape and converts it for the UI. It never changes a
 * status, reason or condition; it only fills in defaults and pairs lists:
 *
 * - notice, clarifying_question, clarifying_field: string, or null when absent or empty
 * - profile_confidence value: string / number / boolean / string[] kept as
 *   they are; anything else becomes text; null stays null
 * - profile_confidence confidence: high / medium / low, anything else null
 * - profile_confidence evidence: a non-empty string, or null; source:
 *   "corrected" or "derived" when the server says so, "extracted" otherwise
 * - status: must be eligible / needs_checking / not_eligible; any other value
 *   rejects the response rather than being reinterpreted
 * - level: central / state, anything else null (no badge)
 * - scheme_name: falls back to the slug when null
 * - caveat_items: caveats paired with caveats_verbatim; a missing flag counts
 *   as not verbatim, so the "verify" note is shown rather than hidden
 * - extra_items: unverified_conditions not in caveats, order kept,
 *   duplicates dropped, each with its own unverified_verbatim flag
 * - list fields default to [], requires_dependent_note to false
 * - checks: kept in the server's order (fails, passes, unknowns). A check
 *   whose outcome isn't pass / fail / unknown is dropped rather than
 *   reinterpreted. A missing rule_verbatim counts as not verbatim, so the
 *   "verify" note is shown; a missing decisive counts as decisive. An older
 *   server's missing list becomes []
 */
export function toMatchResponse(payload: unknown): MatchResponse {
  if (!isRecord(payload) || !Array.isArray(payload["results"])) {
    throw new ApiError("response", "The server sent a response we couldn't read.");
  }
  const profile = Array.isArray(payload["profile_confidence"]) ? payload["profile_confidence"] : [];
  return {
    profile_confidence: profile.filter(isRecord).map(toProfileField),
    clarifying_question: nonEmptyString(payload["clarifying_question"]),
    clarifying_field: nonEmptyString(payload["clarifying_field"]),
    notice: nonEmptyString(payload["notice"]),
    results: payload["results"].map(toSchemeMatch),
  };
}

function toProfileField(item: Record<string, unknown>): ProfileConfidence {
  const value = item["value"];
  const confidence = item["confidence"];
  return {
    evidence: nonEmptyString(item["evidence"]),
    // Anything but "corrected" or "derived" (including an older server's
    // missing key) is extracted.
    source:
      item["source"] === "corrected" || item["source"] === "derived" ? item["source"] : "extracted",
    field: String(item["field"] ?? ""),
    value:
      value === null || value === undefined
        ? null
        : typeof value === "string" || typeof value === "number" || typeof value === "boolean"
          ? value
          : Array.isArray(value)
            ? value.map(String)
            : JSON.stringify(value),
    confidence: CONFIDENCES.includes(confidence as Confidence) ? (confidence as Confidence) : null,
  };
}

function toSchemeMatch(raw: unknown): SchemeMatch {
  if (!isRecord(raw) || typeof raw["slug"] !== "string") {
    throw new ApiError("response", "The server sent a response we couldn't read.");
  }
  const status = raw["status"];
  if (!STATUSES.includes(status as Status)) {
    throw new ApiError("response", `The server sent a result with an unknown status (${String(status)}).`);
  }
  const caveats = stringList(raw["caveats"]);
  const caveatsVerbatim = booleanList(raw["caveats_verbatim"]);
  const unverified = stringList(raw["unverified_conditions"]);
  const unverifiedVerbatim = booleanList(raw["unverified_verbatim"]);
  const level = raw["level"];

  const caveatSet = new Set(caveats);
  const seen = new Set<string>();
  const extraItems: Condition[] = [];
  unverified.forEach((text, i) => {
    if (caveatSet.has(text) || seen.has(text)) return;
    seen.add(text);
    extraItems.push({ text, verbatim: unverifiedVerbatim[i] === true });
  });

  return {
    slug: raw["slug"],
    scheme_name: nonEmptyString(raw["scheme_name"]) ?? raw["slug"],
    level: level === "central" || level === "state" ? level : null,
    status: status as Status,
    reason: typeof raw["reason"] === "string" ? raw["reason"] : "",
    matched_clause: nonEmptyString(raw["matched_clause"]),
    unverified_conditions: unverified,
    unverified_verbatim: unverifiedVerbatim,
    caveats,
    caveats_verbatim: caveatsVerbatim,
    requires_dependent_note: raw["requires_dependent_note"] === true,
    caveat_items: caveats.map((text, i) => ({ text, verbatim: caveatsVerbatim[i] === true })),
    extra_items: extraItems,
    checks: Array.isArray(raw["checks"]) ? raw["checks"].flatMap(toCheck) : [],
    documents: stringList(raw["documents"]),
    apply_url: nonEmptyString(raw["apply_url"]),
    last_updated: nonEmptyString(raw["last_updated"]),
    source_url: nonEmptyString(raw["source_url"]),
  };
}

function toCheck(raw: unknown): Check[] {
  if (!isRecord(raw) || !OUTCOMES.includes(raw["outcome"] as CheckOutcome)) return [];
  return [
    {
      field: String(raw["field"] ?? ""),
      outcome: raw["outcome"] as CheckOutcome,
      your_value: toCheckValue(raw["your_value"]),
      rule_text: nonEmptyString(raw["rule_text"]),
      rule_verbatim: raw["rule_verbatim"] === true,
      decisive: raw["decisive"] !== false,
    },
  ];
}

function toCheckValue(value: unknown): CheckValue {
  if (value === null || value === undefined) return null;
  if (typeof value === "string" || typeof value === "number" || typeof value === "boolean")
    return value;
  if (Array.isArray(value)) return value.map(String);
  if (isRecord(value)) {
    const entries = Object.entries(value).filter(
      (entry): entry is [string, string | number | boolean] =>
        ["string", "number", "boolean"].includes(typeof entry[1]),
    );
    return Object.fromEntries(entries);
  }
  return String(value);
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function nonEmptyString(value: unknown): string | null {
  return typeof value === "string" && value.trim() ? value : null;
}

function stringList(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];
}

function booleanList(value: unknown): boolean[] {
  return Array.isArray(value) ? value.map((item) => item === true) : [];
}
