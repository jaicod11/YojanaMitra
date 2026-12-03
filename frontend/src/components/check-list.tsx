import { CircleCheck, CircleQuestionMark, CircleX } from "lucide-react";

import { asksAboutYou, checkLabel, checkValueText, isStatusRow } from "@/lib/checks";
import { useI18n } from "@/lib/i18n";
import type { Check, CheckOutcome } from "@/lib/scheme-matches";

/** Icon and colour per outcome. Each icon has its own shape and always sits
 * next to its word, so the outcome never rests on colour alone. */
const OUTCOME_STYLE: Record<CheckOutcome, { icon: typeof CircleCheck; className: string }> = {
  pass: { icon: CircleCheck, className: "text-success" },
  fail: { icon: CircleX, className: "text-neutral-status-foreground" },
  unknown: { icon: CircleQuestionMark, className: "text-warning" },
};

/** "How we checked this": one row per condition the matcher checked, in the
 * order given (fails, then passes, then unknowns), and last, when a scheme
 * needs checking but none of those says why, the API's row that does.
 * Display only. Labels are in the UI language; the scheme's own rule text is
 * quoted as it is, in English. */
export function CheckList({ checks }: { checks: readonly Check[] }) {
  return (
    <ul className="space-y-4">
      {checks.map((check, index) => (
        <CheckRow key={`${index}-${check.field}`} check={check} />
      ))}
    </ul>
  );
}

function CheckRow({ check }: { check: Check }) {
  const { locale, t } = useI18n();
  const { icon: Icon, className } = OUTCOME_STYLE[check.outcome];
  const said = checkValueText(check.field, check.your_value, locale);
  return (
    <li
      className={`flex gap-3 ${check.decisive ? "" : "opacity-75"}`}
      data-decisive={check.decisive ? "true" : "false"}
    >
      <Icon aria-hidden="true" className={`mt-0.5 size-5 shrink-0 ${className}`} />
      <div className={`min-w-0 leading-6 ${check.decisive ? "text-sm" : "text-xs"}`}>
        <p className="text-foreground">
          <span className={`font-semibold ${className}`}>{t(`outcome.${check.outcome}`)}</span>
          <span aria-hidden="true"> · </span>
          <span className={check.decisive ? "font-medium" : ""}>
            {checkLabel(check.field, locale)}
          </span>
        </p>
        {(said || asksAboutYou(check.field)) && (
          <p className="text-muted-foreground">
            {said ? t("check.youSaid", { value: said }) : t("check.youDidntSay")}
          </p>
        )}
        {check.rule_text ? (
          <p className="text-muted-foreground">
            <span className="sr-only">{t("check.ruleLabel")}</span>
            <span lang="en">“{check.rule_text}”</span>
            {!check.rule_verbatim && (
              <span className="ml-1 text-xs text-muted-foreground/70">{t("note.notVerbatim")}</span>
            )}
          </p>
        ) : (
          !isStatusRow(check.field) && (
            <p className="text-muted-foreground">{t("check.noRuleText")}</p>
          )
        )}
        {!check.decisive && (
          <p className="text-xs text-muted-foreground">{t("check.notDecisive")}</p>
        )}
      </div>
    </li>
  );
}
