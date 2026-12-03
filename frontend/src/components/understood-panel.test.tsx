// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { UnderstoodPanel } from "@/components/understood-panel";
import { translate } from "@/lib/i18n";

const DERIVED_NOTE = translate("en", "mark.derived");
import { matchRequestBody } from "@/lib/api";
import type { Corrections } from "@/lib/profile-fields";
import type { ProfileConfidence } from "@/lib/scheme-matches";

afterEach(cleanup);

const PROFILE: ProfileConfidence[] = [
  {
    field: "occupation",
    value: "farmer",
    confidence: "high",
    evidence: "I am a farmer",
    source: "extracted",
  },
  {
    field: "age",
    value: 40,
    confidence: "high",
    evidence: "I am 40 years old",
    source: "extracted",
  },
  {
    field: "gender",
    value: "female",
    confidence: "high",
    evidence: "I am a widow",
    source: "extracted",
  },
  { field: "state", value: "Telangana", confidence: "high", evidence: null, source: "corrected" },
  { field: "bpl_household", value: null, confidence: null, evidence: null, source: "corrected" },
];

function renderPanel(props: Partial<{ profile: ProfileConfidence[]; updating: boolean }> = {}) {
  const onUpdate = vi.fn<(changes: Corrections) => void>();
  render(
    <UnderstoodPanel
      profile={props.profile ?? PROFILE}
      updating={props.updating ?? false}
      onUpdate={onUpdate}
    />,
  );
  return onUpdate;
}

function row(label: string) {
  const item = screen.getByText(label, { selector: "p" }).closest("li");
  if (!item) throw new Error(`no row for ${label}`);
  return within(item);
}

describe("what the panel shows", () => {
  it("quotes the person's words, and marks corrected and removed fields in text", () => {
    renderPanel();
    expect(screen.getByRole("heading", { name: "What we understood about you" })).toBeTruthy();
    expect(row("Age").getByText("40")).toBeTruthy();
    expect(row("Age").getByText(/From your words:/).textContent).toContain("I am 40 years old");
    expect(row("State").getByText("You told us")).toBeTruthy();
    expect(row("Below poverty line (BPL)").getByText("You removed this")).toBeTruthy();
    expect(row("Below poverty line (BPL)").getByText("Not given")).toBeTruthy();
  });

  it("says an age was worked out from the date of birth, and quotes the date", () => {
    renderPanel({
      profile: [
        {
          field: "age",
          value: 39,
          confidence: "high",
          evidence: "born on 11 November 1987",
          source: "derived",
        },
      ],
    });
    const age = row("Age");
    expect(age.getByText("39")).toBeTruthy();
    // <q> draws the quote marks, so they aren't in the text.
    expect(age.getByText(/Worked out from your date of birth/).textContent).toBe(
      `${DERIVED_NOTE}: born on 11 November 1987`,
    );
    expect(age.queryByText(/From your words:/)).toBeNull();
    expect(age.getByText("born on 11 November 1987").tagName).toBe("Q");
  });

  it("lets a derived age be edited like any other field", () => {
    const onUpdate = renderPanel({
      profile: [
        {
          field: "age",
          value: 39,
          confidence: "low",
          evidence: "DOB: 05/06/1987",
          source: "derived",
        },
      ],
    });
    fireEvent.click(screen.getByRole("button", { name: "Edit Age" }));
    fireEvent.change(screen.getByRole("spinbutton", { name: "Age" }), { target: { value: "38" } });
    fireEvent.click(screen.getByRole("button", { name: "Done editing Age" }));
    expect(row("Age").getByText(/Update your results to use it/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Update results with your changes" }));
    expect(onUpdate).toHaveBeenCalledWith({ age: 38 });
  });

  it("gives every control an accessible name", () => {
    renderPanel();
    for (const control of [...screen.getAllByRole("button"), ...screen.getAllByRole("combobox")]) {
      expect(control.getAttribute("aria-label") ?? control.textContent).toBeTruthy();
    }
    expect(screen.getByRole("button", { name: "Edit Age" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Remove Gender" })).toBeTruthy();
    expect(screen.getByRole("combobox", { name: "Choose a detail to add" })).toBeTruthy();
  });

  it("makes every control at least 44 px tall and wide (min-h-11 min-w-11)", () => {
    renderPanel();
    for (const control of [...screen.getAllByRole("button"), ...screen.getAllByRole("combobox")]) {
      expect(control.className).toMatch(/\bmin-h-11\b/);
      expect(control.className).toMatch(/\bmin-w-11\b/);
    }
  });
});

describe("edits collect locally and go out in one request", () => {
  it("sends nothing while editing, then every edit at once on Update results", () => {
    const onUpdate = renderPanel();
    const update = screen.getByRole("button", {
      name: "Update results with your changes",
    }) as HTMLButtonElement;
    expect(update.disabled).toBe(true); // nothing to send yet

    fireEvent.click(screen.getByRole("button", { name: "Edit Age" }));
    expect(update.disabled).toBe(true); // not while an editor is open
    fireEvent.change(screen.getByRole("spinbutton", { name: "Age" }), { target: { value: "45" } });
    fireEvent.click(screen.getByRole("button", { name: "Done editing Age" }));
    expect(row("Age").getByText("45")).toBeTruthy();
    expect(row("Age").getByText(/Update your results to use it/)).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Remove Gender" }));
    expect(row("Gender").getByText(/Will be removed/)).toBeTruthy();

    fireEvent.change(screen.getByRole("combobox", { name: "Choose a detail to add" }), {
      target: { value: "caste_category" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Add this detail" }));
    fireEvent.change(screen.getByRole("combobox", { name: "Caste category" }), {
      target: { value: "SC" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Done editing Caste category" }));

    expect(onUpdate).not.toHaveBeenCalled(); // no request per edit
    expect(screen.getByText("3 changes ready to send.")).toBeTruthy();
    fireEvent.click(update);
    expect(onUpdate).toHaveBeenCalledTimes(1);
    expect(onUpdate).toHaveBeenCalledWith({ age: 45, gender: null, caste_category: "SC" });
  });

  it("disables Update results while a request is running", () => {
    renderPanel({ updating: true });
    const update = screen.getByRole("button", {
      name: "Update results with your changes",
    }) as HTMLButtonElement;
    expect(update.disabled).toBe(true);
    expect(update.textContent).toBe("Updating…");
  });

  it("shows a bad value's problem and keeps it out of the request", () => {
    renderPanel();
    fireEvent.click(screen.getByRole("button", { name: "Edit Age" }));
    fireEvent.change(screen.getByRole("spinbutton", { name: "Age" }), { target: { value: "200" } });
    fireEvent.click(screen.getByRole("button", { name: "Done editing Age" }));
    expect(screen.getByRole("alert").textContent).toBe("Enter a number from 1 to 119.");
    fireEvent.click(screen.getByRole("button", { name: "Cancel editing Age" }));
    expect(screen.getByText("No changes yet.")).toBeTruthy();
  });

  it("can undo a change before it is sent", () => {
    renderPanel();
    fireEvent.click(screen.getByRole("button", { name: "Remove Gender" }));
    fireEvent.click(screen.getByRole("button", { name: "Undo change to Gender" }));
    expect(row("Gender").getByText("Female")).toBeTruthy();
    expect(screen.getByText("No changes yet.")).toBeTruthy();
  });

  it("won't remove the level of study while a school class is given", () => {
    renderPanel({
      profile: [
        {
          field: "education_class",
          value: 10,
          confidence: "high",
          evidence: "class 10",
          source: "extracted",
        },
        {
          field: "education_stage",
          value: "undergraduate",
          confidence: "high",
          evidence: "college",
          source: "extracted",
        },
      ],
    });
    const remove = screen.getByRole("button", {
      name: "Remove Level of study",
    }) as HTMLButtonElement;
    expect(remove.disabled).toBe(true);
    expect(screen.getByText(/can't be removed while a school class is given/)).toBeTruthy();
  });
});

describe("the edit → request flow", () => {
  it("puts this round's edits on top of earlier corrections in one request body", () => {
    // index.tsx merges the panel's edits into the corrections already sent,
    // then sends the original query and language with all of them.
    const earlier: Corrections = { state: "Telangana", bpl_household: null };
    let body: ReturnType<typeof matchRequestBody> | null = null;
    const onUpdate = (changes: Corrections) => {
      body = matchRequestBody("I am a farmer", "Hindi", [{ field: "age", text: "52" }], {
        ...earlier,
        ...changes,
      });
    };
    render(<UnderstoodPanel profile={PROFILE} updating={false} onUpdate={onUpdate} />);

    fireEvent.click(screen.getByRole("button", { name: "Edit Work" }));
    fireEvent.change(screen.getByRole("textbox", { name: "Work" }), {
      target: { value: "  Dairy Farmer " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Done editing Work" }));
    fireEvent.click(screen.getByRole("button", { name: "Update results with your changes" }));

    expect(body).toEqual({
      query: "I am a farmer",
      language: "hi",
      answers: [{ field: "age", text: "52" }],
      corrections: { state: "Telangana", bpl_household: null, occupation: "dairy farmer" },
    });
  });
});
