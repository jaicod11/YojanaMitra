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
  type CorrectionValue,
  type Corrections,
  type EditableField,
} from "@/lib/profile-fields";
import type { ProfileConfidence } from "@/lib/scheme-matches";

/** At least 44 px high and wide: every control here is a tap target. */
const TAP = "min-h-11 min-w-11";
/** Shown for a field the API worked out from the person's words: an age from
 * their date of birth, quoted after it. */
export const DERIVED_NOTE = "Worked out from your date of birth";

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
 */
export function UnderstoodPanel({ profile, updating, onUpdate }: Props) {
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
    const parsed = parseDraft(editing, draft);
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
        What we understood about you
      </h2>
      <p className="mt-1 text-sm text-muted-foreground">
        Check these details. Fix anything that's wrong, then update your results.
      </p>

      {rows.length === 0 && (
        <p className="mt-4 text-base text-muted-foreground">
          We couldn't pick out any details from your description yet. Add one below.
        </p>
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
            Add a detail
          </label>
          <select
            id={`${headingId}-add`}
            aria-label="Choose a detail to add"
            value={toAdd}
            onChange={(event) => setToAdd(event.target.value as EditableField | "")}
            className={`${TAP} rounded-md border border-input bg-background px-3 text-base`}
          >
            <option value="">Choose…</option>
            {addable.map((field) => (
              <option key={field} value={field}>
                {fieldLabel(field)}
              </option>
            ))}
          </select>
          <Button
            type="button"
            variant="outline"
            className={TAP}
            aria-label="Add this detail"
            disabled={!toAdd}
            onClick={() => toAdd && startEditing(toAdd)}
          >
            <Plus aria-hidden="true" /> Add
          </Button>
        </div>
      )}

      <div className="mt-5 flex flex-wrap items-center gap-3 border-t border-border pt-4">
        <Button
          type="button"
          variant="hero"
          className={`${TAP} px-6`}
          aria-label="Update results with your changes"
          disabled={updating || changeCount === 0 || editing !== null}
          onClick={() => onUpdate(pending)}
        >
          {updating ? "Updating…" : "Update results"}
        </Button>
        <p className="text-sm text-muted-foreground" aria-live="polite">
          {updating
            ? "Updating your results…"
            : changeCount === 0
              ? "No changes yet."
              : `${changeCount} ${changeCount === 1 ? "change" : "changes"} ready to send.`}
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
  const label = fieldLabel(field);
  const editable = isEditable(field);
  const value = pending ? pendingValue : (item?.value ?? null);
  const removed = value === null;
  const hintId = useId();

  return (
    <li className="py-3">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <p className="text-sm text-muted-foreground">{label}</p>
          <p className="text-base font-semibold text-foreground">{displayValue(field, value)}</p>
          <FieldMark item={item} pending={pending} removed={removed} />
        </div>
        {editable && !editing && (
          <div className="flex shrink-0 flex-wrap gap-2">
            {pending ? (
              <Button
                type="button"
                variant="ghost"
                className={TAP}
                aria-label={`Undo change to ${label}`}
                onClick={props.onUndo}
              >
                <RotateCcw aria-hidden="true" /> Undo
              </Button>
            ) : null}
            <Button
              type="button"
              variant="outline"
              className={TAP}
              aria-label={`Edit ${label}`}
              onClick={props.onEdit}
            >
              <Pencil aria-hidden="true" /> Edit
            </Button>
            {!removed && (
              <Button
                type="button"
                variant="ghost"
                className={TAP}
                aria-label={`Remove ${label}`}
                aria-describedby={stageLocked ? hintId : undefined}
                disabled={stageLocked}
                onClick={props.onRemove}
              >
                <Trash2 aria-hidden="true" /> Remove
              </Button>
            )}
          </div>
        )}
      </div>
      {editable && stageLocked && !removed && !editing && (
        <p id={hintId} className="mt-1 text-xs text-muted-foreground">
          This can't be removed while a school class is given; edit it instead.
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
  const mark = "mt-1 flex items-center gap-1.5 text-sm";
  if (pending) {
    return (
      <p className={`${mark} text-foreground`}>
        <Pencil className="size-4 shrink-0" aria-hidden="true" />
        {removed
          ? "Will be removed when you update your results"
          : "Changed. Update your results to use it"}
      </p>
    );
  }
  if (item?.source === "corrected") {
    return removed ? (
      <p className={`${mark} text-foreground`}>
        <CircleSlash className="size-4 shrink-0" aria-hidden="true" /> You removed this
      </p>
    ) : (
      <p className={`${mark} text-foreground`}>
        <UserCheck className="size-4 shrink-0" aria-hidden="true" /> You told us
      </p>
    );
  }
  if (item?.source === "derived") {
    return (
      <p className={`${mark} text-muted-foreground`}>
        <CalendarDays className="size-4 shrink-0" aria-hidden="true" />
        <span>
          {DERIVED_NOTE}
          {item.evidence && (
            <>
              : <q className="italic">{item.evidence}</q>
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
          From your words: <q className="italic">{item.evidence}</q>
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
  const spec = EDITABLE_FIELDS[field];
  const label = fieldLabel(field);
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
            {fieldOptions(field).map(([value, optionLabel]) => (
              <option key={value} value={value}>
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
          aria-label={`Done editing ${label}`}
        >
          Done
        </Button>
        <Button
          type="button"
          variant="ghost"
          className={TAP}
          aria-label={`Cancel editing ${label}`}
          onClick={onCancel}
        >
          Cancel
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
