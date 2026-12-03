import {
  CalendarDays,
  CircleSlash,
  Pencil,
  Plus,
  Quote,
  RotateCcw,
  Trash2,
  UserCheck,
} from "lucide-react";
import { useId, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import {
  EDITABLE_FIELDS,
  EDITABLE_FIELD_NAMES,
  displayValue,
  draftOf,
  fieldLabel,
  fieldOptions,
  isEditable,
  parseDraft,
  valueLang,
  type CorrectionValue,
  type Corrections,
  type EditableField,
} from "@/lib/profile-fields";
import { useI18n } from "@/lib/i18n";
import type { ProfileConfidence } from "@/lib/scheme-matches";

/** At least 44 px high and wide: every control here is a tap target. */
const TAP = "min-h-11 min-w-11";

type Props = {
  /** What the server understood, as the last response returned it. */
  profile: ProfileConfidence[];
  /** A request is running: nothing can be sent until it ends. */
  updating: boolean;
  /** Send these edits, all in one request. Called only from "Update results". */
  onUpdate: (changes: Corrections) => void;
};

/**
 * "What we understood about you": every field the server understood, with
 * the person's own words it came from (for an age worked out from a date of
 * birth, that date), or a mark when the person corrected or removed it.
 * Edits collect here, locally; nothing is sent until "Update
 * results", which sends them all at once. Remount it (a new key) when a new
 * response arrives, so its pending edits clear.
 *
 * Labels are in the UI language; the person's own words are quoted in the
 * language they searched in.
 */
export function UnderstoodPanel({ profile, updating, onUpdate }: Props) {
  const { locale, t } = useI18n();
  const [pending, setPending] = useState<Corrections>({});
  const [editing, setEditing] = useState<EditableField | null>(null);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [toAdd, setToAdd] = useState<EditableField | "">("");
  const headingId = useId();

  const byField = new Map(profile.map((item) => [item.field, item]));
  const pendingFields = Object.keys(pending) as EditableField[];
  const rows = [
    ...profile.map((item) => item.field),
    ...pendingFields.filter((f) => !byField.has(f)),
  ];
  const addable = EDITABLE_FIELD_NAMES.filter((f) => !rows.includes(f) && f !== editing);
  const changeCount = pendingFields.length;

  function valueNow(field: string): unknown {
    if (isEditable(field) && field in pending) return pending[field];
    return byField.get(field)?.value ?? null;
  }

  function startEditing(field: EditableField) {
    setEditing(field);
    setDraft(draftOf(field, valueNow(field)));
    setError(null);
  }

  function finishEditing(event: FormEvent) {
    event.preventDefault();
    if (!editing) return;
    const parsed = parseDraft(editing, draft, locale);
    if ("error" in parsed) {
      setError(parsed.error);
      return;
    }
    setPending({ ...pending, [editing]: parsed.value });
    setEditing(null);
    setToAdd("");
  }

  function setPendingValue(field: EditableField, value: CorrectionValue) {
    setPending({ ...pending, [field]: value });
  }

  function undo(field: EditableField) {
    const next = { ...pending };
    delete next[field];
    setPending(next);
  }

  return (
    <section
      aria-labelledby={headingId}
      className="mt-8 rounded-lg border border-border bg-surface px-5 py-5 sm:px-6"
    >
      <h2 id={headingId} className="text-lg font-semibold text-foreground">
        {t("panel.heading")}
      </h2>
      <p className="mt-1 text-sm text-muted-foreground">{t("panel.intro")}</p>

      {rows.length === 0 && (
        <p className="mt-4 text-base text-muted-foreground">{t("panel.empty")}</p>
      )}

      <ul className="mt-4 divide-y divide-border">
        {rows.map((field) => (
          <FieldRow
            key={field}
            field={field}
            item={byField.get(field)}
            pending={isEditable(field) && field in pending}
            pendingValue={isEditable(field) ? pending[field] : undefined}
            editing={editing === field}
            draft={draft}
            error={editing === field ? error : null}
            stageLocked={field === "education_stage" && valueNow("education_class") !== null}
            onEdit={() => isEditable(field) && startEditing(field)}
            onRemove={() => isEditable(field) && setPendingValue(field, null)}
            onUndo={() => isEditable(field) && undo(field)}
            onDraft={setDraft}
            onDone={finishEditing}
            onCancel={() => setEditing(null)}
          />
        ))}
      </ul>

      {editing && !rows.includes(editing) && (
        <div className="mt-4 border-t border-border pt-4">
          <FieldEditor
            field={editing}
            draft={draft}
            error={error}
            onDraft={setDraft}
            onDone={finishEditing}
            onCancel={() => {
              setEditing(null);
              setToAdd("");
            }}
          />
        </div>
      )}

      {addable.length > 0 && !(editing && !rows.includes(editing)) && (
        <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-border pt-4">
          <label htmlFor={`${headingId}-add`} className="text-sm font-medium text-foreground">
            {t("panel.addLabel")}
          </label>
          <select
            id={`${headingId}-add`}
            aria-label={t("panel.addChooseAria")}
            value={toAdd}
            onChange={(event) => setToAdd(event.target.value as EditableField | "")}
            className={`${TAP} rounded-md border border-input bg-background px-3 text-base`}
          >
            <option value="">{t("panel.addChoose")}</option>
            {addable.map((field) => (
              <option key={field} value={field}>
                {fieldLabel(field, locale)}
              </option>
            ))}
          </select>
          <Button
            type="button"
            variant="outline"
            className={TAP}
            aria-label={t("panel.addAria")}
            disabled={!toAdd}
            onClick={() => toAdd && startEditing(toAdd)}
          >
            <Plus aria-hidden="true" /> {t("panel.add")}
          </Button>
        </div>
      )}

      <div className="mt-5 flex flex-wrap items-center gap-3 border-t border-border pt-4">
        <Button
          type="button"
          variant="hero"
          className={`${TAP} px-6`}
          aria-label={t("panel.updateAria")}
          disabled={updating || changeCount === 0 || editing !== null}
          onClick={() => onUpdate(pending)}
        >
          {updating ? t("panel.updatingButton") : t("action.updateResults")}
        </Button>
        <p className="text-sm text-muted-foreground" aria-live="polite">
          {updating
            ? t("panel.updating")
            : changeCount === 0
              ? t("panel.noChanges")
              : t(changeCount === 1 ? "panel.changes.one" : "panel.changes.many", {
                  n: changeCount,
                })}
        </p>
      </div>
    </section>
  );
}

type FieldRowProps = {
  field: string;
  item: ProfileConfidence | undefined;
  pending: boolean;
  pendingValue: CorrectionValue | undefined;
  editing: boolean;
  draft: string;
  error: string | null;
  stageLocked: boolean;
  onEdit: () => void;
  onRemove: () => void;
  onUndo: () => void;
  onDraft: (value: string) => void;
  onDone: (event: FormEvent) => void;
  onCancel: () => void;
};

function FieldRow(props: FieldRowProps) {
  const { field, item, pending, pendingValue, editing, stageLocked } = props;
  const { locale, t } = useI18n();
  const label = fieldLabel(field, locale);
  const editable = isEditable(field);
  const value = pending ? pendingValue : (item?.value ?? null);
  const removed = value === null;
  const hintId = useId();
  // The API's own English words (a state, an occupation) are marked as
  // English; a value the person typed or chose here is not.
  const shownLang =
    !pending && item?.source !== "corrected" ? (valueLang(field, value) ?? undefined) : undefined;

  return (
    <li className="py-3">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <p className="text-sm text-muted-foreground">{label}</p>
          <p className="text-base font-semibold text-foreground" lang={shownLang}>
            {displayValue(field, value, locale)}
          </p>
          <FieldMark item={item} pending={pending} removed={removed} />
        </div>
        {editable && !editing && (
          <div className="flex shrink-0 flex-wrap gap-2">
            {pending ? (
              <Button
                type="button"
                variant="ghost"
                className={TAP}
                aria-label={t("row.undoAria", { label })}
                onClick={props.onUndo}
              >
                <RotateCcw aria-hidden="true" /> {t("row.undo")}
              </Button>
            ) : null}
            <Button
              type="button"
              variant="outline"
              className={TAP}
              aria-label={t("row.editAria", { label })}
              onClick={props.onEdit}
            >
              <Pencil aria-hidden="true" /> {t("row.edit")}
            </Button>
            {!removed && (
              <Button
                type="button"
                variant="ghost"
                className={TAP}
                aria-label={t("row.removeAria", { label })}
                aria-describedby={stageLocked ? hintId : undefined}
                disabled={stageLocked}
                onClick={props.onRemove}
              >
                <Trash2 aria-hidden="true" /> {t("row.remove")}
              </Button>
            )}
          </div>
        )}
      </div>
      {editable && stageLocked && !removed && !editing && (
        <p id={hintId} className="mt-1 text-xs text-muted-foreground">
          {t("row.stageLocked")}
        </p>
      )}
      {isEditable(field) && editing && (
        <div className="mt-3">
          <FieldEditor
            field={field}
            draft={props.draft}
            error={props.error}
            onDraft={props.onDraft}
            onDone={props.onDone}
            onCancel={props.onCancel}
          />
        </div>
      )}
    </li>
  );
}

function FieldMark({
  item,
  pending,
  removed,
}: {
  item: ProfileConfidence | undefined;
  pending: boolean;
  removed: boolean;
}) {
  const { searchLocale, t } = useI18n();
  const mark = "mt-1 flex items-center gap-1.5 text-sm";
  if (pending) {
    return (
      <p className={`${mark} text-foreground`}>
        <Pencil className="size-4 shrink-0" aria-hidden="true" />
        {removed ? t("mark.willRemove") : t("mark.changed")}
      </p>
    );
  }
  if (item?.source === "corrected") {
    return removed ? (
      <p className={`${mark} text-foreground`}>
        <CircleSlash className="size-4 shrink-0" aria-hidden="true" /> {t("mark.removed")}
      </p>
    ) : (
      <p className={`${mark} text-foreground`}>
        <UserCheck className="size-4 shrink-0" aria-hidden="true" /> {t("mark.toldUs")}
      </p>
    );
  }
  // An age worked out from a date of birth quotes the date, and an extracted
  // field the words it came from: the person's own words, in their language.
  if (item?.source === "derived") {
    return (
      <p className={`${mark} text-muted-foreground`}>
        <CalendarDays className="size-4 shrink-0" aria-hidden="true" />
        <span>
          {t("mark.derived")}
          {item.evidence && (
            <>
              :{" "}
              <q className="italic" lang={searchLocale}>
                {item.evidence}
              </q>
            </>
          )}
        </span>
      </p>
    );
  }
  if (item?.evidence) {
    return (
      <p className={`${mark} text-muted-foreground`}>
        <Quote className="size-4 shrink-0" aria-hidden="true" />
        <span>
          {t("mark.fromWords")}:{" "}
          <q className="italic" lang={searchLocale}>
            {item.evidence}
          </q>
        </span>
      </p>
    );
  }
  return null;
}

type FieldEditorProps = {
  field: EditableField;
  draft: string;
  error: string | null;
  onDraft: (value: string) => void;
  onDone: (event: FormEvent) => void;
  onCancel: () => void;
};

function FieldEditor({ field, draft, error, onDraft, onDone, onCancel }: FieldEditorProps) {
  const { locale, t } = useI18n();
  const spec = EDITABLE_FIELDS[field];
  const label = fieldLabel(field, locale);
  const errorId = useId();
  const control = `${TAP} w-full rounded-md border border-input bg-background px-3 text-base sm:w-72`;
  const describedBy = error ? errorId : undefined;

  return (
    // noValidate: the browser's own min/max check would block the submit and
    // show its tooltip instead of the message below, which matches the API's rules.
    <form onSubmit={onDone} noValidate className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        {spec.type === "enum" || spec.type === "boolean" ? (
          <select
            aria-label={label}
            aria-describedby={describedBy}
            value={draft}
            onChange={(event) => onDraft(event.target.value)}
            className={control}
          >
            {fieldOptions(field, locale).map(([value, optionLabel]) => (
              // A value with no label of its own (a state's name) is shown
              // as the API names it, in English.
              <option key={value} value={value} lang={optionLabel === value ? "en" : undefined}>
                {optionLabel}
              </option>
            ))}
          </select>
        ) : (
          <input
            aria-label={label}
            aria-describedby={describedBy}
            aria-invalid={error ? true : undefined}
            type={spec.type === "text" ? "text" : "number"}
            inputMode={
              spec.type === "integer" ? "numeric" : spec.type === "number" ? "decimal" : undefined
            }
            min={spec.type === "text" ? undefined : spec.min}
            max={spec.type === "text" ? undefined : spec.max}
            step={spec.type === "number" ? "any" : undefined}
            maxLength={spec.type === "text" ? spec.max_length : undefined}
            value={draft}
            onChange={(event) => onDraft(event.target.value)}
            className={control}
          />
        )}
        <Button
          type="submit"
          variant="outline"
          className={TAP}
          aria-label={t("editor.doneAria", { label })}
        >
          {t("editor.done")}
        </Button>
        <Button
          type="button"
          variant="ghost"
          className={TAP}
          aria-label={t("editor.cancelAria", { label })}
          onClick={onCancel}
        >
          {t("editor.cancel")}
        </Button>
      </div>
      {error && (
        <p id={errorId} role="alert" className="text-sm text-foreground">
          {error}
        </p>
      )}
    </form>
  );
}
