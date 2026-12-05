import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  ApiError,
  DEFAULT_REQUEST_TIMEOUT_MS,
  HEALTH_POLL_MS,
  REQUEST_TIMEOUT_MS,
  fetchMatches,
  isServerStartingUp,
  limitKind,
  requestTimeoutMs,
  resetServerReady,
  subscribeServerStartingUp,
} from "@/lib/api";

// What deployment added to api.ts: the timeout from VITE_REQUEST_TIMEOUT_MS,
// the server's limit refusals as their own error kinds, and asking /health
// before the first request. fetch is a stub throughout: no network.

const BASE = "http://api.test";
const EMPTY = { profile_confidence: [], clarifying_question: null, notice: null, results: [] };

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status });
}

/** A fetch stub: /health answers from `health` in turn (the last one
 * repeats), /match from `match`. Every URL asked is kept in .urls. */
function server(health: Array<() => Response>, match: () => Response = () => json(EMPTY)) {
  const urls: string[] = [];
  let i = 0;
  const fetchStub = vi.fn(async (url: string) => {
    urls.push(url);
    if (url.endsWith("/health")) {
      const answer = health[Math.min(i, health.length - 1)]!;
      i += 1;
      return answer();
    }
    return match();
  });
  vi.stubGlobal("fetch", fetchStub);
  return { urls };
}

const down = () => {
  throw new TypeError("Failed to fetch");
};
const up = () => json({ status: "ok" });

beforeEach(() => {
  vi.stubEnv("VITE_API_BASE_URL", BASE);
  vi.stubEnv("VITE_USE_MOCK", "false");
  resetServerReady();
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
  resetServerReady();
});

describe("VITE_REQUEST_TIMEOUT_MS", () => {
  it("defaults to 120 seconds", () => {
    expect(DEFAULT_REQUEST_TIMEOUT_MS).toBe(120_000);
    expect(requestTimeoutMs(undefined)).toBe(120_000);
    expect(requestTimeoutMs("")).toBe(120_000);
    expect(REQUEST_TIMEOUT_MS).toBe(requestTimeoutMs(import.meta.env.VITE_REQUEST_TIMEOUT_MS));
  });

  it("takes a whole number of milliseconds, at least 1000", () => {
    expect(requestTimeoutMs("90000")).toBe(90_000);
    expect(requestTimeoutMs(" 180000 ")).toBe(180_000);
    for (const bad of ["999", "0", "-5", "abc", "1.5", "120s"])
      expect(requestTimeoutMs(bad)).toBe(DEFAULT_REQUEST_TIMEOUT_MS);
  });
});

describe("limitKind", () => {
  it("reads the server's reason on a 429 or 503", () => {
    expect(limitKind(503, '{"detail": "x", "reason": "busy"}')).toBe("busy");
    expect(limitKind(429, '{"detail": "x", "reason": "minute"}')).toBe("rateMinute");
    expect(limitKind(429, '{"detail": "x", "reason": "day"}')).toBe("rateDay");
    expect(limitKind(429, '{"detail": "x", "reason": "cap"}')).toBe("dailyCap");
  });

  it("is null for anything else", () => {
    expect(limitKind(503, "<html>Service Unavailable</html>")).toBeNull(); // the proxy's own 503
    expect(limitKind(503, '{"detail": "x"}')).toBeNull();
    expect(limitKind(500, '{"reason": "busy"}')).toBeNull();
    expect(limitKind(429, '{"reason": "constructor"}')).toBeNull();
    expect(limitKind(429, '{"reason": 1}')).toBeNull();
  });
});

describe("fetchMatches and the limits", () => {
  it.each([
    [429, "cap", "dailyCap"],
    [429, "minute", "rateMinute"],
    [429, "day", "rateDay"],
    [503, "busy", "busy"],
  ] as const)(
    "a %s with reason %s is a %s error, without the server's text",
    async (status, reason, kind) => {
      server([up], () => json({ detail: "हिंदी में संदेश", reason }, status));
      const error = await fetchMatches("I am a farmer", "Hindi").catch((e: unknown) => e);
      expect(error).toBeInstanceOf(ApiError);
      expect((error as ApiError).kind).toBe(kind);
      expect((error as ApiError).status).toBe(status);
      expect((error as ApiError).detail).toBeNull();
    },
  );

  it("a 503 with no reason is still an http error", async () => {
    server([up], () => new Response("Service Unavailable", { status: 503 }));
    const error = (await fetchMatches("I am a farmer", "English").catch(
      (e: unknown) => e,
    )) as ApiError;
    expect(error.kind).toBe("http");
  });
});

describe("asking /health before the first request", () => {
  it("asks once; later requests go straight to /match", async () => {
    const { urls } = server([up]);
    await fetchMatches("I am a farmer", "English");
    await fetchMatches("I am a farmer", "English");
    expect(urls).toEqual([`${BASE}/health`, `${BASE}/match`, `${BASE}/match`]);
    expect(isServerStartingUp()).toBe(false);
  });

  it("says the server is starting while /health doesn't answer, then sends the request", async () => {
    vi.useFakeTimers();
    const { urls } = server([down, () => json({}, 502), up]);
    const seen: boolean[] = [];
    const unsubscribe = subscribeServerStartingUp(() => seen.push(isServerStartingUp()));

    const pending = fetchMatches("I am a farmer", "English");
    await vi.advanceTimersByTimeAsync(0);
    expect(isServerStartingUp()).toBe(true);
    expect(urls).toEqual([`${BASE}/health`]);

    await vi.advanceTimersByTimeAsync(HEALTH_POLL_MS); // a 502 from the proxy: not up yet
    expect(isServerStartingUp()).toBe(true);
    await vi.advanceTimersByTimeAsync(HEALTH_POLL_MS); // up
    await expect(pending).resolves.toMatchObject({ results: [] });

    expect(urls).toEqual([`${BASE}/health`, `${BASE}/health`, `${BASE}/health`, `${BASE}/match`]);
    expect(isServerStartingUp()).toBe(false);
    expect(seen).toEqual([true, false]);
    unsubscribe();
  });

  it("gives up waiting after REQUEST_TIMEOUT_MS and sends the request anyway", async () => {
    vi.useFakeTimers();
    const { urls } = server([down], down as () => Response);
    const pending = fetchMatches("I am a farmer", "English").catch((e: unknown) => e);
    await vi.advanceTimersByTimeAsync(REQUEST_TIMEOUT_MS + HEALTH_POLL_MS);
    const error = (await pending) as ApiError;
    expect(error.kind).toBe("network");
    expect(urls.at(-1)).toBe(`${BASE}/match`);
    expect(urls.filter((u) => u.endsWith("/health")).length).toBe(
      REQUEST_TIMEOUT_MS / HEALTH_POLL_MS + 1,
    );
    expect(isServerStartingUp()).toBe(false);
  });

  it("asks again after a request that couldn't reach the server", async () => {
    let reachable = false;
    const { urls } = server([up], () => {
      if (!reachable) throw new TypeError("Failed to fetch");
      return json(EMPTY);
    });
    expect(((await fetchMatches("a", "English").catch((e: unknown) => e)) as ApiError).kind).toBe(
      "network",
    );
    reachable = true;
    await fetchMatches("a", "English");
    expect(urls).toEqual([`${BASE}/health`, `${BASE}/match`, `${BASE}/health`, `${BASE}/match`]);
  });

  it("never asks in mock mode", async () => {
    vi.useFakeTimers();
    vi.stubEnv("VITE_USE_MOCK", "true");
    const { urls } = server([up]);
    const pending = fetchMatches("a", "English");
    await vi.advanceTimersByTimeAsync(2000);
    await pending;
    expect(urls).toEqual([]);
  });
});
