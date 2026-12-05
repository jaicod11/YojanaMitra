import { afterEach, describe, expect, it, vi } from "vitest";

import { fetchMatches, matchRequestBody, resetServerReady, toMatchResponse } from "@/lib/api";
import { parseDraft } from "@/lib/profile-fields";

// The parts of api.ts that corrections added: the two new profile fields
// (evidence, source), and corrections in the request body.

function payload(profile: unknown[]) {
  return { profile_confidence: profile, clarifying_question: null, notice: null, results: [] };
}

describe("toMatchResponse: evidence and source", () => {
  it("keeps the person's words and the source as the server sends them", () => {
    const response = toMatchResponse(
      payload([
        {
          field: "age",
          value: 40,
          confidence: "high",
          evidence: "I am 40 years old",
          source: "extracted",
        },
        {
          field: "state",
          value: "Telangana",
          confidence: "high",
          evidence: null,
          source: "corrected",
        },
        { field: "gender", value: null, confidence: null, evidence: null, source: "corrected" },
      ]),
    );
    expect(response.profile_confidence).toEqual([
      {
        field: "age",
        value: 40,
        confidence: "high",
        evidence: "I am 40 years old",
        source: "extracted",
      },
      {
        field: "state",
        value: "Telangana",
        confidence: "high",
        evidence: null,
        source: "corrected",
      },
      { field: "gender", value: null, confidence: null, evidence: null, source: "corrected" },
    ]);
  });

  it("treats a missing or unknown source as extracted, and empty evidence as none", () => {
    const response = toMatchResponse(
      payload([
        { field: "age", value: 40, confidence: "high" },
        { field: "state", value: "Bihar", confidence: "high", evidence: "  ", source: "typed" },
      ]),
    );
    expect(response.profile_confidence.map((p) => [p.evidence, p.source])).toEqual([
      [null, "extracted"],
      [null, "extracted"],
    ]);
  });
});

describe("matchRequestBody", () => {
  it("leaves out empty answers and corrections, as before they existed", () => {
    expect(matchRequestBody("I am a farmer", "Hindi")).toEqual({
      query: "I am a farmer",
      language: "hi",
    });
    expect(
      matchRequestBody("I am a farmer", "English", [{ field: "state", text: "  " }], {}),
    ).toEqual({
      query: "I am a farmer",
      language: "en",
    });
  });

  it("sends every answer with its field, and every correction, removals as null", () => {
    expect(
      matchRequestBody(
        "I am a farmer",
        "Telugu",
        [
          { field: "state", text: " Telangana " },
          { field: null, text: "I have a BPL card" },
        ],
        { age: 45, gender: null, bpl_household: true },
      ),
    ).toEqual({
      query: "I am a farmer",
      language: "te",
      answers: [
        { field: "state", text: "Telangana" },
        { field: null, text: "I have a BPL card" },
      ],
      corrections: { age: 45, gender: null, bpl_household: true },
    });
  });
});

describe("fetchMatches sends the corrections", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
    resetServerReady();
  });

  it("POSTs them in the JSON body with the original query and language", async () => {
    vi.stubEnv("VITE_API_BASE_URL", "http://api.test/");
    vi.stubEnv("VITE_USE_MOCK", "false");
    // GET /health first (the server is up), then POST /match.
    const fetchSpy = vi.fn(
      async (url: string, _init?: RequestInit) =>
        new Response(JSON.stringify(url.endsWith("/health") ? { status: "ok" } : payload([])), {
          status: 200,
        }),
    );
    vi.stubGlobal("fetch", fetchSpy);

    await fetchMatches("I am a farmer", "English", undefined, { state: "Telangana", age: null });

    expect(fetchSpy.mock.calls.map(([url]) => url)).toEqual([
      "http://api.test/health",
      "http://api.test/match",
    ]);
    const [url, init] = fetchSpy.mock.calls[1] ?? [];
    expect(url).toBe("http://api.test/match");
    expect(JSON.parse(String(init?.body))).toEqual({
      query: "I am a farmer",
      language: "en",
      corrections: { state: "Telangana", age: null },
    });
  });
});

describe("parseDraft mirrors the API's checks", () => {
  it.each([
    ["age", "45", { value: 45 }],
    ["age", "4.5", { error: "Enter a whole number." }],
    ["age", "0", { error: "Enter a number from 1 to 119." }],
    ["land_acres", "2.5", { value: 2.5 }],
    ["annual_income_inr", "", { error: "Enter a whole number." }],
    ["occupation", "  Tea   Stall Owner ", { value: "tea stall owner" }],
    ["occupation", "   ", { error: "Type something, or use Remove instead." }],
    ["state", "Telangana", { value: "Telangana" }],
    ["state", "Atlantis", { error: "Choose one of the options." }],
    ["bpl_household", "false", { value: false }],
  ] as const)("%s %j", (field, raw, expected) => {
    expect(parseDraft(field, raw, "en")).toEqual(expected);
  });
});
