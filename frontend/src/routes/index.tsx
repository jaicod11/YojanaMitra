import { useMutation } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import {
  ArrowLeft,
  ArrowUpRight,
  Check,
  Clock,
  FileText,
  Info,
  Languages,
  Leaf,
  LoaderCircle,
  Search,
  ShieldCheck,
  Square,
  TriangleAlert,
  Users,
  Volume2,
  WifiOff,
} from "lucide-react";
import {
  useEffect,
  useState,
  useSyncExternalStore,
  type Dispatch,
  type FormEvent,
  type SetStateAction,
} from "react";

import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { CheckList } from "@/components/check-list";
import { ClarifyPanel } from "@/components/clarify-panel";
import { UnderstoodPanel } from "@/components/understood-panel";
import { DictationNotes, MicButton } from "@/components/voice-input";
import { useDictation } from "@/hooks/use-dictation";
import {
  ApiError,
  REQUEST_TIMEOUT_MS,
  fetchMatches,
  isServerStartingUp,
  subscribeServerStartingUp,
} from "@/lib/api";
import { appendTranscript, cancelDictation } from "@/lib/dictation";
import { nextFollowUp, type Answer, type FollowUp } from "@/lib/follow-up";
import {
  I18nProvider,
  LANGUAGE_NAMES,
  LOCALES,
  formatDate,
  setUiLanguage,
  useDocumentLanguage,
  useI18n,
  useUiLanguage,
  type Locale,
} from "@/lib/i18n";
import type { Corrections } from "@/lib/profile-fields";
import {
  cardSegments,
  readAloud,
  readingId,
  stopReading,
  useReadingId,
  useVoices,
  voiceFor,
} from "@/lib/read-aloud";
import {
  LANGUAGE_BY_CODE,
  LANGUAGE_CODES,
  type Condition,
  type Language,
  type MatchResponse,
  type SchemeMatch,
} from "@/lib/scheme-matches";

export const Route = createFileRoute("/")({
  // The server renders English; once the page runs, useDocumentLanguage()
  // keeps <html lang> and the title in the UI language.
  head: () => ({
    meta: [
      { title: "YojanaMitra — Find government schemes for you" },
      { name: "description", content: "Describe your situation in simple words and discover government welfare schemes you may qualify for." },
      { property: "og:title", content: "YojanaMitra — Find government schemes for you" },
      { property: "og:description", content: "A multilingual assistant matching Indian citizens with relevant welfare schemes." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: Index,
});

/** How long a request runs before the loading message says it can take a while. */
const SLOW_AFTER_MS = 15_000;

type MatchVariables = {
  query: string;
  language: Language;
  answers?: Answer[];
  corrections?: Corrections;
};

function Index() {
  const [query, setQuery] = useState("");
  // The UI language, from the selector. Labels switch at once; results
  // already on screen keep the language they were searched in.
  const uiLocale = useUiLanguage();
  const language = LANGUAGE_BY_CODE[uiLocale];
  useDocumentLanguage(uiLocale);
  // The description the person searched with, and the language of the
  // results on screen (set when a response arrives). Both stay the same for
  // every follow-up request; replies travel separately as `answers`, and
  // fixes to what was understood as `corrections`. Only "Search again"
  // changes the language.
  const [originalQuery, setOriginalQuery] = useState("");
  const [searchLanguage, setSearchLanguage] = useState<Language>("English");
  // Every follow-up reply so far, each with the field its question asked about.
  const [answers, setAnswers] = useState<Answer[]>([]);
  const [answer, setAnswer] = useState("");
  // "Skip": no more follow-up questions for this search.
  const [stopAsking, setStopAsking] = useState(false);
  // Every correction sent so far, in React state only; never stored.
  const [corrections, setCorrections] = useState<Corrections>({});
  const [response, setResponse] = useState<MatchResponse | null>(null);
  // Bumped on every response, so the panel's unsent edits clear when new results arrive.
  const [responseVersion, setResponseVersion] = useState(0);

  const mutation = useMutation({
    mutationFn: ({ query, language, answers, corrections }: MatchVariables) =>
      fetchMatches(query, language, answers, corrections),
    onSuccess: (data, variables) => {
      setResponse(data);
      setSearchLanguage(variables.language);
      setResponseVersion((version) => version + 1);
    },
  });

  /** Every request goes through here. A new request (a search, an answer, a
   * correction, "Search again", a retry) stops any card being read aloud. */
  function send(variables: MatchVariables) {
    stopReading();
    mutation.mutate(variables);
  }

  // A language switch stops reading aloud too, and so does leaving the page.
  useEffect(() => stopReading(), [uiLocale]);
  useEffect(() => () => stopReading(), []);

  /** The original description and language, with every answer and correction so far. */
  function followUp(nextAnswers: Answer[], nextCorrections: Corrections): MatchVariables {
    const variables: MatchVariables = { query: originalQuery, language: searchLanguage };
    if (nextAnswers.length > 0) variables.answers = nextAnswers;
    if (Object.keys(nextCorrections).length > 0) variables.corrections = nextCorrections;
    return variables;
  }
  const slow = useSlowFlag(mutation.isPending, mutation.submittedAt);
  // The server hasn't answered /health yet (api.ts waitForServer).
  const startingUp = useSyncExternalStore(
    subscribeServerStartingUp,
    isServerStartingUp,
    () => false,
  );
  const error = mutation.error ? toApiError(mutation.error) : null;

  function search(event: FormEvent) {
    event.preventDefault();
    const description = query.trim();
    if (!description) return;
    setOriginalQuery(description);
    setAnswers([]);
    setAnswer("");
    setStopAsking(false);
    setCorrections({});
    setResponse(null);
    send({ query: description, language });
  }

  // The question on screen, if any: at most MAX_CLARIFY_ROUNDS per search,
  // never a field already asked, none after Skip, none while a request runs.
  const current = mutation.isPending ? null : nextFollowUp(response, answers, stopAsking);

  function submitAnswer(event: FormEvent) {
    event.preventDefault();
    const text = answer.trim();
    if (!text || !current) return;
    // Every answer so far goes with the original description, each with the
    // field its question asked about, so no field is asked twice; so do the
    // corrections.
    const next = [...answers, { field: current.field, text }];
    setAnswers(next);
    setAnswer("");
    send(followUp(next, corrections));
  }

  /** "Update results" in the panel: this round's edits on top of the earlier
   * corrections, all in one request. */
  function updateCorrections(changes: Corrections) {
    const next = { ...corrections, ...changes };
    setCorrections(next);
    send(followUp(answers, next));
  }

  /** "Search again": the same search (description, answers and corrections
   * so far) in the UI language. Until it answers, the results on screen and
   * their language stay as they were. */
  function searchAgain() {
    const variables: MatchVariables = { ...followUp(answers, corrections), language };
    send(variables);
  }

  function retry() {
    if (mutation.variables) send(mutation.variables);
  }

  function startOver() {
    stopReading();
    mutation.reset();
    setQuery("");
    setOriginalQuery("");
    setAnswers([]);
    setAnswer("");
    setStopAsking(false);
    setCorrections({});
    setResponse(null);
  }

  return (
    <I18nProvider locale={uiLocale} searchLocale={LANGUAGE_CODES[searchLanguage]}>
      <main className="min-h-screen bg-background">
        <Header locale={uiLocale} />
        {!response && !mutation.isPending && !error && (
          <InputScreen query={query} setQuery={setQuery} onSubmit={search} />
        )}
        {!response && mutation.isPending && <LoadingScreen slow={slow} startingUp={startingUp} />}
        {!response && !mutation.isPending && error && (
          <ErrorScreen error={error} onRetry={retry} onStartOver={startOver} />
        )}
        {response && (
          <ResultsScreen
            response={response}
            followUp={current}
            language={searchLanguage}
            uiLanguage={language}
            onSearchAgain={searchAgain}
            answer={answer}
            setAnswer={setAnswer}
            onAnswer={submitAnswer}
            onSkip={() => setStopAsking(true)}
            updating={mutation.isPending}
            slow={slow}
            startingUp={startingUp}
            error={mutation.isPending ? null : error}
            onRetry={retry}
            onStartOver={startOver}
            responseVersion={responseVersion}
            onCorrect={updateCorrections}
          />
        )}
      </main>
    </I18nProvider>
  );
}

/** True once the current request has been running for SLOW_AFTER_MS. */
function useSlowFlag(pending: boolean, startedAt: number): boolean {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    setSlow(false);
    if (!pending) return undefined;
    const timer = window.setTimeout(() => setSlow(true), SLOW_AFTER_MS);
    return () => window.clearTimeout(timer);
  }, [pending, startedAt]);
  return slow;
}

function toApiError(error: Error): ApiError {
  return error instanceof ApiError ? error : new ApiError("response", "Something went wrong. Please try again.");
}

function Header({ locale }: { locale: Locale }) {
  const { t } = useI18n();
  return (
    <header className="border-b border-border bg-background/95">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-5 py-5 sm:px-8">
        <div className="flex items-center gap-3">
          <div className="flex size-10 items-center justify-center rounded-md bg-primary text-primary-foreground" aria-hidden="true">
            <Leaf className="size-5" />
          </div>
          <div>
            <p className="text-xl font-bold text-foreground">Yojana<span className="text-primary">Mitra</span></p>
            <p className="hidden text-xs text-muted-foreground sm:block">{t("header.tagline")}</p>
          </div>
        </div>
        <div className="w-36 sm:w-44">
          <Select value={locale} onValueChange={(value) => setUiLanguage(value as Locale)}>
            <SelectTrigger
              aria-label={t("header.chooseLanguage")}
              className="h-11 border-border bg-surface text-base shadow-none"
            >
              <Languages className="mr-2 size-4 text-primary" />
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {/* Each language is named in its own script, whatever the UI language. */}
              {LOCALES.map((code) => (
                <SelectItem key={code} value={code} className="text-base">
                  <span lang={code}>{LANGUAGE_NAMES[code]}</span>
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>
    </header>
  );
}

function InputScreen({
  query,
  setQuery,
  onSubmit,
}: {
  query: string;
  setQuery: Dispatch<SetStateAction<string>>;
  onSubmit: (event: FormEvent) => void;
}) {
  const { locale, t } = useI18n();
  // A new search runs in the UI language, so the microphone listens in it.
  // A final transcript goes into the box; only the person sends it.
  const dictation = useDictation(locale, (text) =>
    setQuery((current) => appendTranscript(current, text)),
  );

  function submit(event: FormEvent) {
    dictation.cancel();
    onSubmit(event);
  }

  return (
    <section className="mx-auto flex max-w-4xl flex-col px-5 pb-20 pt-16 sm:px-8 sm:pt-24">
      <div className="max-w-3xl">
        <p className="mb-4 flex items-center gap-2 text-sm font-semibold text-primary">
          <ShieldCheck className="size-4" /> {t("input.trust")}
        </p>
        <h1 className="text-4xl font-bold leading-tight text-foreground sm:text-6xl">
          {t("input.heading")}
        </h1>
        <p className="mt-6 max-w-2xl text-lg leading-8 text-muted-foreground">{t("input.intro")}</p>
      </div>

      <form
        onSubmit={submit}
        className="mt-12 rounded-lg border border-border bg-card p-5 shadow-2xl shadow-background/30 sm:p-8"
      >
        <label
          htmlFor="situation"
          className="mb-3 block text-lg font-semibold text-card-foreground"
        >
          {t("input.label")}
        </label>
        <div className="relative">
          <Textarea
            id="situation"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={t("input.placeholder")}
            className="min-h-44 resize-none border-border bg-surface px-5 py-4 pr-14 text-lg leading-8 shadow-none placeholder:text-muted-foreground/80 focus-visible:ring-2"
          />
          <MicButton dictation={dictation} className="absolute bottom-3 right-3" />
        </div>
        <DictationNotes dictation={dictation} speechLocale={locale} />
        <div className="mt-5 flex flex-col-reverse items-start justify-between gap-4 sm:flex-row sm:items-center">
          <p className="text-sm leading-6 text-muted-foreground">{t("input.privacy")}</p>
          <Button type="submit" variant="hero" size="xl" disabled={!query.trim()} className="w-full sm:w-auto">
            {t("input.submit")} <Search className="size-5" />
          </Button>
        </div>
      </form>
    </section>
  );
}

function LoadingScreen({ slow, startingUp }: { slow: boolean; startingUp: boolean }) {
  const { t } = useI18n();
  return (
    <section className="mx-auto flex min-h-[68vh] max-w-xl flex-col items-center justify-center px-5 text-center" aria-live="polite">
      <div className="flex size-16 items-center justify-center rounded-full border border-primary/30 bg-surface">
        <LoaderCircle className="size-8 animate-spin text-primary" />
      </div>
      <h1 className="mt-7 text-2xl font-semibold text-foreground">{t("loading.heading")}</h1>
      <p className="mt-3 text-base text-muted-foreground">{t("loading.body")}</p>
      {startingUp ? (
        <p className="mt-3 text-base font-medium text-foreground">{t("loading.startingUp")}</p>
      ) : (
        slow && <p className="mt-3 text-base font-medium text-foreground">{t("loading.slow")}</p>
      )}
    </section>
  );
}

const errorIcons: Record<ApiError["kind"], typeof Clock> = {
  network: WifiOff,
  timeout: Clock,
  http: TriangleAlert,
  response: TriangleAlert,
  config: TriangleAlert,
  busy: Clock,
  rateMinute: Clock,
  rateDay: Clock,
  dailyCap: Clock,
};

/** The error's title and message in the UI language, by its kind. */
function useErrorText(error: ApiError): { title: string; body: string } {
  const { t } = useI18n();
  return {
    title: t(`error.${error.kind}.title`),
    body: t(`error.${error.kind}.body`, { seconds: REQUEST_TIMEOUT_MS / 1000 }),
  };
}

/** What the server said about an HTTP error, as it said it (in English). */
function ServerDetail({ error }: { error: ApiError }) {
  const { t } = useI18n();
  if (!error.detail) return null;
  return (
    <span className="block text-sm text-muted-foreground">
      {t("error.serverSaid")} <span lang="en">{error.detail}</span>
    </span>
  );
}

function ErrorScreen({ error, onRetry, onStartOver }: { error: ApiError; onRetry: () => void; onStartOver: () => void }) {
  const { t } = useI18n();
  const { title, body } = useErrorText(error);
  const Icon = errorIcons[error.kind];
  return (
    <section className="mx-auto flex min-h-[68vh] max-w-xl flex-col items-center justify-center px-5 text-center" role="alert">
      <div className="flex size-16 items-center justify-center rounded-full border border-warning/30 bg-surface">
        <Icon className="size-8 text-warning" />
      </div>
      <h1 className="mt-7 text-2xl font-semibold text-foreground">{title}</h1>
      <p className="mt-3 text-base leading-7 text-muted-foreground">
        {body}
        <ServerDetail error={error} />
      </p>
      {error.status !== null && (
        <p className="mt-2 text-xs text-muted-foreground">
          {t("error.code", { status: String(error.status) })}
        </p>
      )}
      <div className="mt-8 flex flex-wrap justify-center gap-3">
        <Button variant="hero" size="xl" onClick={onRetry}>
          {t("action.tryAgain")}
        </Button>
        <Button variant="ghost" size="xl" onClick={onStartOver}>
          {t("action.startOver")}
        </Button>
      </div>
    </section>
  );
}

const statusOrder: Record<SchemeMatch["status"], number> = {
  eligible: 0,
  needs_checking: 1,
  not_eligible: 2,
};

type ResultsScreenProps = {
  response: MatchResponse;
  /** The follow-up question to show, or null. */
  followUp: FollowUp | null;
  /** The language the results on screen were searched in. Follow-ups keep
   * it, and the income choices put its words into the answer. */
  language: Language;
  /** The UI language. When it differs, "Search again" offers the results in it. */
  uiLanguage: Language;
  onSearchAgain: () => void;
  answer: string;
  setAnswer: (value: string) => void;
  onAnswer: (event: FormEvent) => void;
  onSkip: () => void;
  updating: boolean;
  slow: boolean;
  startingUp: boolean;
  error: ApiError | null;
  onRetry: () => void;
  onStartOver: () => void;
  /** Changes with every response, so the understood panel remounts and its unsent edits clear. */
  responseVersion: number;
  onCorrect: (changes: Corrections) => void;
};

function ResultsScreen({
  response,
  followUp,
  language,
  uiLanguage,
  onSearchAgain,
  answer,
  setAnswer,
  onAnswer,
  onSkip,
  updating,
  slow,
  startingUp,
  error,
  onRetry,
  onStartOver,
  responseVersion,
  onCorrect,
}: ResultsScreenProps) {
  const { t } = useI18n();
  const resultsLang = LANGUAGE_CODES[language];
  const uiLang = LANGUAGE_CODES[uiLanguage];
  // Listen only where this device has a voice for the results' language.
  const voices = useVoices();
  const listenVoices = voices && voiceFor(voices, resultsLang) ? voices : null;
  const sortedResults = [...response.results].sort(
    (a, b) => statusOrder[a.status] - statusOrder[b.status]
  );

  const counts = {
    eligible: sortedResults.filter((scheme) => scheme.status === "eligible").length,
    needs_checking: sortedResults.filter((scheme) => scheme.status === "needs_checking").length,
    not_eligible: sortedResults.filter((scheme) => scheme.status === "not_eligible").length,
  };
  const countSummary = (["eligible", "needs_checking", "not_eligible"] as const)
    .filter((status) => counts[status] > 0)
    .map((status) => t(`results.count.${status}`, { n: counts[status] }))
    .join(" · ");

  return (
    <section className="mx-auto max-w-6xl px-5 pb-24 pt-10 sm:px-8 sm:pt-14">
      <Button
        variant="ghost"
        onClick={onStartOver}
        className="mb-8 px-0 text-muted-foreground hover:bg-transparent hover:text-foreground"
      >
        <ArrowLeft /> {t("action.startOver")}
      </Button>
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm font-semibold text-primary">{t("results.kicker")}</p>
          <h1 className="mt-2 text-3xl font-bold text-foreground sm:text-4xl">
            {t("results.heading")}
          </h1>
        </div>
        <p className="text-base text-muted-foreground">
          {t("results.found", { n: response.results.length })}
          {countSummary && <span className="block text-sm sm:text-right">{countSummary}</span>}
        </p>
      </div>

      {uiLanguage !== language && (
        <div
          className="mt-6 flex flex-col gap-3 rounded-lg border border-primary/30 bg-surface px-5 py-4 sm:flex-row sm:items-center sm:justify-between"
          role="status"
        >
          <p className="flex items-center gap-3 text-base text-foreground">
            <Languages className="size-5 shrink-0 text-primary" aria-hidden="true" />
            {t("results.searchAgain", { language: t(`language.${uiLang}`) })}
          </p>
          <Button
            variant="hero"
            size="lg"
            onClick={onSearchAgain}
            disabled={updating}
            className="shrink-0"
          >
            {t("results.searchAgain.button")}
          </Button>
        </div>
      )}

      {updating && (
        <div className="mt-6 flex items-center gap-3 rounded-lg border border-primary/30 bg-surface px-5 py-4" aria-live="polite">
          <LoaderCircle className="size-5 shrink-0 animate-spin text-primary" />
          <p className="text-base text-foreground">
            {t("results.updating")}
            {(startingUp || slow) && (
              <span className="block text-sm text-muted-foreground">
                {t(startingUp ? "loading.startingUp" : "loading.slow")}
              </span>
            )}
          </p>
        </div>
      )}

      {error && <ErrorBanner error={error} onRetry={onRetry} />}

      {response.notice && (
        <div className="mt-6 flex gap-3 rounded-lg border border-warning/40 bg-warning/10 px-5 py-4" role="status">
          <Info className="mt-0.5 size-5 shrink-0 text-warning" />
          {/* From the API, in the language the results were searched in. */}
          <p className="text-base font-medium leading-7 text-foreground" lang={resultsLang}>
            {response.notice}
          </p>
        </div>
      )}

      {followUp && (
        <ClarifyPanel
          followUp={followUp}
          language={language}
          answer={answer}
          setAnswer={setAnswer}
          onAnswer={onAnswer}
          onSkip={onSkip}
        />
      )}

      <UnderstoodPanel
        key={responseVersion}
        profile={response.profile_confidence}
        updating={updating}
        onUpdate={onCorrect}
      />

      {sortedResults.length === 0 ? (
        <div className="mt-8 rounded-lg border border-border bg-card px-6 py-10 text-center">
          <p className="text-lg font-semibold text-card-foreground">{t("results.none.title")}</p>
          <p className="mt-2 text-base text-muted-foreground">{t("results.none.body")}</p>
        </div>
      ) : (
        <div className="mt-8 grid gap-5">
          {sortedResults.map((scheme) => (
            <SchemeCard key={scheme.slug} scheme={scheme} voices={listenVoices} />
          ))}
        </div>
      )}
      <p className="mt-8 text-sm leading-6 text-muted-foreground">{t("results.disclaimer")}</p>
    </section>
  );
}

function ErrorBanner({ error, onRetry }: { error: ApiError; onRetry: () => void }) {
  const { t } = useI18n();
  const { title, body } = useErrorText(error);
  const Icon = errorIcons[error.kind];
  return (
    <div className="mt-6 flex flex-col gap-3 rounded-lg border border-warning/40 bg-surface px-5 py-4 sm:flex-row sm:items-center sm:justify-between" role="alert">
      <div className="flex gap-3">
        <Icon className="mt-0.5 size-5 shrink-0 text-warning" />
        <p className="text-base text-foreground">
          <span className="font-semibold">{title}.</span> {body}
          <ServerDetail error={error} />
          <span className="block text-sm text-muted-foreground">{t("error.staleResults")}</span>
        </p>
      </div>
      <Button variant="hero" size="lg" onClick={onRetry} className="shrink-0">
        {t("action.tryAgain")}
      </Button>
    </div>
  );
}

const statusDetails = {
  eligible: { className: "border-success/30 bg-success/15 text-success", icon: Check },
  needs_checking: { className: "border-warning/30 bg-warning/15 text-warning", icon: Search },
  not_eligible: {
    className: "border-neutral-status/40 bg-neutral-status/15 text-neutral-status-foreground",
    icon: ShieldCheck,
  },
};

/** The scheme's own conditions, quoted as they are (the corpus is English). */
function ConditionList({ items }: { items: Condition[] }) {
  const { t } = useI18n();
  return (
    <ul className="space-y-2 text-sm leading-6 text-muted-foreground">
      {items.map((item, index) => (
        <li key={`${index}-${item.text}`} className="flex gap-2">
          <span aria-hidden="true">•</span>
          <span>
            <span lang="en">{item.text}</span>
            {!item.verbatim && (
              <span className="ml-1 text-xs text-muted-foreground/70">{t("note.notVerbatim")}</span>
            )}
          </span>
        </li>
      ))}
    </ul>
  );
}

/** One scheme. Labels are in the UI language. The scheme's name and its own
 * text (rule, conditions, documents) are English, as the corpus is; the
 * reason is in the language the results were searched in. */
function SchemeCard({
  scheme,
  voices,
}: {
  scheme: SchemeMatch;
  voices: SpeechSynthesisVoice[] | null;
}) {
  const { locale, searchLocale, t } = useI18n();
  const status = statusDetails[scheme.status];
  const StatusIcon = status.icon;
  const date = formatDate(scheme.last_updated, locale);
  const hasDocuments = scheme.documents.length > 0;

  return (
    <article className="rounded-lg border border-border bg-card p-5 sm:p-7">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            {scheme.level && (
              <Badge
                variant="outline"
                className="border-primary/30 bg-primary/10 uppercase text-primary"
              >
                {t(`level.${scheme.level}`)}
              </Badge>
            )}
            <Badge variant="outline" className={status.className}>
              <StatusIcon className="mr-1.5 size-3.5" />
              {t(`status.${scheme.status}`)}
            </Badge>
          </div>
          <h2 className="mt-4 text-2xl font-bold text-card-foreground" lang="en">
            {scheme.scheme_name}
          </h2>
          {voices && <ListenButton scheme={scheme} voices={voices} resultsLocale={searchLocale} />}
          <p
            className="mt-3 max-w-3xl text-base leading-7 text-muted-foreground"
            lang={searchLocale}
          >
            {scheme.reason}
          </p>
        </div>
        {scheme.apply_url && (
          <Button asChild variant="hero" size="lg" className="w-full shrink-0 sm:w-auto">
            <a href={scheme.apply_url} target="_blank" rel="noreferrer">
              {t("card.apply")} <ArrowUpRight />
            </a>
          </Button>
        )}
      </div>

      {scheme.requires_dependent_note && (
        <p className="mt-5 flex items-center gap-2 text-sm text-foreground">
          <Users className="size-4 shrink-0 text-warning" />
          {t("card.dependents")}
        </p>
      )}

      <div className={`mt-6 grid gap-5 border-t border-border pt-5 ${hasDocuments ? "md:grid-cols-[1.3fr_1fr] md:gap-8" : ""}`}>
        <Accordion type="multiple">
          {scheme.checks.length > 0 && (
            <AccordionItem value="checks" className="border-none">
              <AccordionTrigger className="py-2 text-base text-foreground hover:text-primary hover:no-underline">
                {t("card.checks", { n: scheme.checks.length })}
              </AccordionTrigger>
              <AccordionContent className="pt-2">
                <CheckList checks={scheme.checks} />
              </AccordionContent>
            </AccordionItem>
          )}
          {scheme.caveat_items.length > 0 && (
            <AccordionItem value="caveats" className="border-none">
              <AccordionTrigger className="py-2 text-base text-foreground hover:text-primary hover:no-underline">
                {t("card.caveats", { n: scheme.caveat_items.length })}
              </AccordionTrigger>
              <AccordionContent className="pt-2"><ConditionList items={scheme.caveat_items} /></AccordionContent>
            </AccordionItem>
          )}
          {scheme.extra_items.length > 0 && (
            <AccordionItem value="also-noted" className="border-none">
              <AccordionTrigger className="py-2 text-base text-foreground hover:text-primary hover:no-underline">
                {t("card.extra", { n: scheme.extra_items.length })}
              </AccordionTrigger>
              <AccordionContent className="pt-2"><ConditionList items={scheme.extra_items} /></AccordionContent>
            </AccordionItem>
          )}
          {scheme.matched_clause && (
            <AccordionItem value="rule" className="border-none">
              <AccordionTrigger className="py-2 text-base text-foreground hover:text-primary hover:no-underline">
                {t("card.rule")}
              </AccordionTrigger>
              <AccordionContent className="pt-2 text-base leading-7 text-muted-foreground">
                <span lang="en">“{scheme.matched_clause}”</span>
              </AccordionContent>
            </AccordionItem>
          )}
        </Accordion>
        {hasDocuments && (
          <div>
            <p className="flex items-center gap-2 text-sm font-semibold text-gold-soft">
              <FileText className="size-4" /> {t("card.documents")}
            </p>
            <ul
              className="mt-3 grid gap-2 text-sm text-muted-foreground sm:grid-cols-2 md:grid-cols-1"
              lang="en"
            >
              {scheme.documents.map((document, index) => (
                <li key={`${index}-${document}`} className="flex items-center gap-2"><span className="size-1.5 rounded-full bg-primary" />{document}</li>
              ))}
            </ul>
          </div>
        )}
      </div>

      <div className="mt-6 border-t border-border pt-4">
        <p className="text-xs text-muted-foreground">
          {date ? t("card.date", { date }) : t("card.noDate")}
        </p>
      </div>
    </article>
  );
}

/** "Listen" / "Stop" on a card: reads the status and the reason in the
 * results' language, then the scheme's name and documents in English
 * (read-aloud.ts). Only one card reads at a time; starting stops any
 * dictation, so the microphone doesn't pick up the speakers. */
function ListenButton({
  scheme,
  voices,
  resultsLocale,
}: {
  scheme: SchemeMatch;
  voices: SpeechSynthesisVoice[];
  resultsLocale: Locale;
}) {
  const { t } = useI18n();
  const reading = useReadingId() === scheme.slug;
  // The card going away stops its reading.
  useEffect(
    () => () => {
      if (readingId() === scheme.slug) stopReading();
    },
    [scheme.slug],
  );

  function toggle() {
    if (reading) {
      stopReading();
      return;
    }
    cancelDictation();
    readAloud(scheme.slug, cardSegments(scheme, resultsLocale), voices);
  }

  return (
    <Button
      type="button"
      variant={reading ? "default" : "outline"}
      aria-pressed={reading}
      aria-label={reading ? t("listen.stopAria") : t("listen.startAria")}
      onClick={toggle}
      className="mt-3 min-h-11 min-w-11 px-4"
    >
      {reading ? <Square aria-hidden="true" /> : <Volume2 aria-hidden="true" />}
      {reading ? t("listen.stop") : t("listen.start")}
    </Button>
  );
}
