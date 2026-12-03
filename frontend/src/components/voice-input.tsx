import { AudioLines, Mic, Square, TriangleAlert } from "lucide-react";

import { Button } from "@/components/ui/button";
import type { Dictation } from "@/hooks/use-dictation";
import { useI18n, type Locale } from "@/lib/i18n";
import { cn } from "@/lib/utils";

/** The microphone button: "Start voice input" / "Stop voice input", pressed
 * while recording, with a stop icon then, so the state never rests on
 * colour alone. A 44 px target. Nothing where the browser can't do it. */
export function MicButton({ dictation, className }: { dictation: Dictation; className?: string }) {
  const { t } = useI18n();
  if (!dictation.supported) return null;
  const on = dictation.listening;
  return (
    <Button
      type="button"
      variant={on ? "default" : "ghost"}
      size="icon"
      aria-label={on ? t("speech.stop") : t("speech.start")}
      aria-pressed={on}
      onClick={dictation.toggle}
      className={cn("size-11", on ? "" : "text-primary hover:bg-accent", className)}
    >
      {on ? (
        <Square className="size-5" aria-hidden="true" />
      ) : (
        <Mic className="size-5" aria-hidden="true" />
      )}
    </Button>
  );
}

/**
 * What goes under a box with a microphone:
 * - the words not final yet, on their own dashed, italic line (in the
 *   recognition's language), until they become final and move into the box;
 * - a live status line, "Listening… speak now" with a sound icon, then
 *   "Stopped listening. Check the text, then send it yourself.";
 * - an error, in the UI language;
 * - who processes the speech, and that nothing is kept.
 */
export function DictationNotes({
  dictation,
  speechLocale,
}: {
  dictation: Dictation;
  speechLocale: Locale;
}) {
  const { t } = useI18n();
  if (!dictation.supported) return null;
  return (
    <div className="mt-3 space-y-2">
      {dictation.interim && (
        <p
          className="rounded-md border border-dashed border-primary/40 px-3 py-2 text-base italic text-muted-foreground"
          lang={speechLocale}
          data-interim=""
        >
          {dictation.interim}
        </p>
      )}
      <p
        role="status"
        aria-live="polite"
        className="flex min-h-5 items-center gap-2 text-sm font-medium text-foreground"
      >
        {dictation.status === "listening" && (
          <>
            <AudioLines className="size-4 shrink-0 animate-pulse text-primary" aria-hidden="true" />
            {t("speech.listening")}
          </>
        )}
        {dictation.status === "stopped" && !dictation.error && t("speech.stopped")}
      </p>
      {dictation.error && (
        <p role="alert" className="flex items-start gap-2 text-sm text-foreground">
          <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden="true" />
          {t(`speech.error.${dictation.error}`)}
        </p>
      )}
      <p className="text-xs leading-5 text-muted-foreground">{t("speech.privacy")}</p>
    </div>
  );
}
