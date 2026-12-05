"""Limits for a public POST /match: how many run at once, how many one client
may send, and how many new searches may spend LLM quota in a day.

Why. Once the API has a public URL, anyone can call /match, and every search
the caches can't answer spends the free-tier LLM quota (Gemini per project,
Groq per organisation) and holds bge-m3 for a while. PROJECT_STATUS §3.4 C4.

What, each from the environment with a safe default (Settings.from_env):
- MAX_CONCURRENT_MATCH (2): at most this many /match requests are worked on
  at once; one more gets 503 "busy, try again in a minute". A request waiting
  for an identical one (single flight, main.py) holds a place too.
- RATE_LIMIT_PER_MINUTE (5) and RATE_LIMIT_PER_DAY (30): per client IP, in
  any 60 seconds and per UTC day. Over either: 429. Only requests that were
  worked on count; a 429 or 503 doesn't.
- GLOBAL_DAILY_CAP (40): new searches, per UTC day, for the whole server. A
  request counts the first time it would call an LLM (call_gate below), so an
  answer that comes entirely from the caches never counts, and a request is
  refused before it spends anything. 0 means cached answers only.
- TRUSTED_PROXY_IPS (none): the reverse proxy's address(es). X-Forwarded-For
  is read only on a connection from one of them; from anyone else it is
  ignored, so a client can't pick its own address to dodge the per-IP limit.
- HEALTH_TOKEN (none): /health shows providers and flags only to a request
  whose X-Health-Token matches it.

Messages are in the request's language (en, hi, te; others get English), and
the JSON carries a "reason" ("busy", "minute", "day", "cap") for the
frontend.

None of this reads or changes a result: a request under the limits gets
exactly the response it got before. call_gate passes every call through
unchanged, and only raises CapReached instead of making the first LLM call of
a request when the day's cap is used up.
"""
import contextvars
import functools
import hmac
import ipaddress
import logging
import os
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone

log = logging.getLogger("yojanamitra.api")

MINUTE_S = 60
DAY_S = 86_400


def env_int(name, default, minimum, environ=None):
    """An integer setting: the default when unset or blank; also, with a
    warning, when it isn't a whole number or is below `minimum`."""
    environ = os.environ if environ is None else environ
    raw = (environ.get(name) or "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        log.warning("%s is not a whole number; using %s", name, default)
        return default
    if value < minimum:
        log.warning("%s must be at least %s; using %s", name, minimum, default)
        return default
    return value


def env_ips(name, environ=None):
    """A comma-separated list of IP addresses; anything else is skipped with
    a warning (only its name is logged, never the value)."""
    environ = os.environ if environ is None else environ
    ips = set()
    for item in (environ.get(name) or "").split(","):
        item = item.strip()
        if not item:
            continue
        try:
            ips.add(str(ipaddress.ip_address(item)))
        except ValueError:
            log.warning("%s has an entry that is not an IP address; it is ignored", name)
    return frozenset(ips)


@dataclass(frozen=True)
class Settings:
    max_concurrent: int = 2
    per_minute: int = 5
    per_day: int = 30
    global_daily: int = 40
    trusted_proxies: frozenset = field(default_factory=frozenset)
    health_token: str = ""

    @classmethod
    def from_env(cls, environ=None):
        environ = os.environ if environ is None else environ
        return cls(
            max_concurrent=env_int("MAX_CONCURRENT_MATCH", 2, 1, environ),
            per_minute=env_int("RATE_LIMIT_PER_MINUTE", 5, 1, environ),
            per_day=env_int("RATE_LIMIT_PER_DAY", 30, 1, environ),
            global_daily=env_int("GLOBAL_DAILY_CAP", 40, 0, environ),
            trusted_proxies=env_ips("TRUSTED_PROXY_IPS", environ),
            health_token=(environ.get("HEALTH_TOKEN") or "").strip(),
        )

    def describe(self):
        """The start-up log line: numbers and yes/no only, never the token."""
        return (f"limits: concurrent={self.max_concurrent} per_ip={self.per_minute}/min,{self.per_day}/day "
                f"global_cap={self.global_daily}/day trusted_proxies={len(self.trusted_proxies)} "
                f"health_token={'set' if self.health_token else 'unset'}")


def utc_day(now):
    return datetime.fromtimestamp(now, timezone.utc).date()


def seconds_to_utc_midnight(now):
    return max(1, int(DAY_S - now % DAY_S))


# ---------------------------------------------------------------------------
# Who is asking
# ---------------------------------------------------------------------------

def client_ip(peer, forwarded_for, trusted):
    """The client's address: the connection's own, unless the connection comes
    from a trusted proxy that says who it forwarded (the last address in
    X-Forwarded-For, the one that proxy added)."""
    if peer and peer in trusted and forwarded_for:
        last = forwarded_for.split(",")[-1].strip()
        try:
            return str(ipaddress.ip_address(last))
        except ValueError:
            pass
    return peer or "unknown"


def health_token_ok(sent, expected):
    """True only when a token is configured and the request sent exactly it."""
    if not expected or not sent:
        return False
    return hmac.compare_digest(sent.encode("utf-8"), expected.encode("utf-8"))


# ---------------------------------------------------------------------------
# The three limits
# ---------------------------------------------------------------------------

class Slots:
    """At most `size` requests at once; try_acquire never waits."""

    def __init__(self, size):
        self.size = size
        self._sem = threading.BoundedSemaphore(size)

    def try_acquire(self):
        return self._sem.acquire(blocking=False)

    def release(self):
        self._sem.release()


class RateLimiter:
    """Per client: at most per_minute requests in any 60 seconds and per_day
    in a UTC day."""

    MAX_CLIENTS = 10_000          # forget idle clients beyond this many

    def __init__(self, per_minute, per_day, clock=time.time):
        self.per_minute, self.per_day, self.clock = per_minute, per_day, clock
        self._recent = {}         # client -> deque of request times in the last minute
        self._daily = {}          # client -> (UTC day, count)
        self._lock = threading.Lock()

    def take(self, client):
        """None, and the request is counted; or "minute" / "day", the limit it
        would break, and nothing is counted."""
        now = self.clock()
        day = utc_day(now)
        with self._lock:
            if len(self._recent) > self.MAX_CLIENTS:
                self._forget_idle(now, day)
            recent = self._recent.setdefault(client, deque())
            while recent and now - recent[0] >= MINUTE_S:
                recent.popleft()
            seen_day, count = self._daily.get(client, (day, 0))
            if seen_day != day:
                count = 0
            if count >= self.per_day:
                return "day"
            if len(recent) >= self.per_minute:
                return "minute"
            recent.append(now)
            self._daily[client] = (day, count + 1)
            return None

    def give_back(self, client):
        """Uncount the request just counted (it was then refused as busy)."""
        with self._lock:
            recent = self._recent.get(client)
            if recent:
                recent.pop()
            seen_day, count = self._daily.get(client, (None, 0))
            if count:
                self._daily[client] = (seen_day, count - 1)

    def retry_after(self, client, reason):
        now = self.clock()
        if reason == "day":
            return seconds_to_utc_midnight(now)
        with self._lock:
            recent = self._recent.get(client)
            oldest = recent[0] if recent else now
        return max(1, int(MINUTE_S - (now - oldest)) + 1)

    def _forget_idle(self, now, day):
        for client in [c for c, r in self._recent.items() if not r or now - r[-1] >= MINUTE_S]:
            if self._daily.get(client, (None, 0))[0] != day:
                self._daily.pop(client, None)
            self._recent.pop(client, None)


class DailyCap:
    """At most `limit` takes per UTC day, for the whole server."""

    def __init__(self, limit, clock=time.time):
        self.limit, self.clock = limit, clock
        self._day, self._used = None, 0
        self._lock = threading.Lock()

    def take(self):
        with self._lock:
            day = utc_day(self.clock())
            if day != self._day:
                self._day, self._used = day, 0
            if self._used >= self.limit:
                return False
            self._used += 1
            return True

    def used_today(self):
        with self._lock:
            return self._used if self._day == utc_day(self.clock()) else 0


# ---------------------------------------------------------------------------
# Counting a request against the daily cap at its first LLM call
# ---------------------------------------------------------------------------

class CapReached(Exception):
    """Today's cap is used up, raised instead of a request's first LLM call.
    Not an UnderstandError, so nothing in the pipeline catches it and turns
    it into a degraded answer: the request ends with a 429."""


class _Budget:
    __slots__ = ("cap", "counted")

    def __init__(self, cap):
        self.cap, self.counted = cap, False


_BUDGET = contextvars.ContextVar("yojanamitra_llm_budget", default=None)


def call_gate(generate_fn):
    """generate_fn (understand._generate, the one route every LLM call takes),
    counting the request it is called in against its DailyCap at the first
    call. Outside a request (scripts, start-up, tests that don't ask for it)
    every call passes straight through. Wrapping twice wraps once."""
    if getattr(generate_fn, "_counts_daily_cap", False):
        return generate_fn

    @functools.wraps(generate_fn)
    def gated(prompt, *args, **kwargs):
        budget = _BUDGET.get()
        if budget is not None and not budget.counted:
            if not budget.cap.take():
                raise CapReached("today's cap of new searches is used up")
            budget.counted = True
        return generate_fn(prompt, *args, **kwargs)

    gated._counts_daily_cap = True
    return gated


class counting:
    """`with counting(cap) as budget:` makes the LLM calls in this block count
    against cap; budget.counted says afterwards whether any was made."""

    def __init__(self, cap):
        self.budget = _Budget(cap)
        self._token = None

    def __enter__(self):
        self._token = _BUDGET.set(self.budget)
        return self.budget

    def __exit__(self, *exc):
        _BUDGET.reset(self._token)
        return False


# ---------------------------------------------------------------------------
# Messages, in the request's language
# ---------------------------------------------------------------------------

STATUS = {"busy": 503, "minute": 429, "day": 429, "cap": 429}
MESSAGES = {
    "busy": {
        "en": "The server is busy with other searches. Please try again in a minute.",
        "hi": "सर्वर अभी दूसरी खोजों में व्यस्त है। कृपया एक मिनट बाद फिर कोशिश करें।",
        "te": "సర్వర్ ఇప్పుడు వేరే శోధనలతో బిజీగా ఉంది. దయచేసి ఒక నిమిషం తర్వాత మళ్లీ ప్రయత్నించండి.",
    },
    "minute": {
        "en": "Too many searches from your connection in the last minute. Please wait a minute and try again.",
        "hi": "पिछले एक मिनट में आपके कनेक्शन से बहुत ज़्यादा खोजें हुईं। कृपया एक मिनट रुककर फिर कोशिश करें।",
        "te": "గత నిమిషంలో మీ కనెక్షన్ నుంచి చాలా ఎక్కువ శోధనలు వచ్చాయి. దయచేసి ఒక నిమిషం ఆగి మళ్లీ ప్రయత్నించండి.",
    },
    "day": {
        "en": "You have reached today's limit of searches from your connection. Please try again tomorrow.",
        "hi": "आपके कनेक्शन से आज की खोजों की सीमा पूरी हो गई है। कृपया कल फिर कोशिश करें।",
        "te": "మీ కనెక్షన్ నుంచి ఈ రోజు శోధనల పరిమితి పూర్తయింది. దయచేసి రేపు మళ్లీ ప్రయత్నించండి.",
    },
    "cap": {
        "en": "Today's new searches are used up on this free service. Please try again tomorrow.",
        "hi": "इस मुफ़्त सेवा पर आज की नई खोजें पूरी हो गई हैं। कृपया कल फिर कोशिश करें।",
        "te": "ఈ ఉచిత సేవలో ఈ రోజు కొత్త శోధనలు అయిపోయాయి. దయచేసి రేపు మళ్లీ ప్రయత్నించండి.",
    },
}


def message(reason, language):
    texts = MESSAGES[reason]
    return texts.get(language, texts["en"])


# ---------------------------------------------------------------------------
# All of it, for main.py
# ---------------------------------------------------------------------------

class Refused(Exception):
    """A request refused by a limit: reason, status, message and Retry-After."""

    def __init__(self, reason, language, retry_after):
        super().__init__(reason)
        self.reason, self.status = reason, STATUS[reason]
        self.message, self.retry_after = message(reason, language), retry_after

    def body(self):
        return {"detail": self.message, "reason": self.reason}


class Guard:
    """The limits for one server process, built from Settings."""

    def __init__(self, settings, clock=time.time):
        self.settings = settings
        self.slots = Slots(settings.max_concurrent)
        self.per_ip = RateLimiter(settings.per_minute, settings.per_day, clock)
        self.cap = DailyCap(settings.global_daily, clock)

    def client(self, peer, forwarded_for):
        return client_ip(peer, forwarded_for, self.settings.trusted_proxies)

    def run(self, client, language, work):
        """work() under every limit; raises Refused when one says no."""
        reason = self.per_ip.take(client)
        if reason:
            raise Refused(reason, language, self.per_ip.retry_after(client, reason))
        if not self.slots.try_acquire():
            self.per_ip.give_back(client)
            raise Refused("busy", language, MINUTE_S)
        try:
            with counting(self.cap):
                try:
                    return work()
                except CapReached:
                    raise Refused("cap", language, seconds_to_utc_midnight(self.cap.clock())) from None
        finally:
            self.slots.release()
