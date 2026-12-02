// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState, type FormEvent } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ClarifyPanel } from "@/components/clarify-panel";
import { nextFollowUp, type Answer } from "@/lib/follow-up";
import type { Language, MatchResponse } from "@/lib/scheme-matches";

afterEach(cleanup);

type Asking = Pick<MatchResponse, "clarifying_question" | "clarifying_field">;

/** The follow-up part of index.tsx: answers carry their field, Skip stops asking. */
function Harness({
  responses,
  onSend,
  language = "English",
}: {
  responses: Asking[];
  onSend: (answers: Answer[]) => void;
  language?: Language;
}) {
  const [answers, setAnswers] = useState<Answer[]>([]);
  const [answer, setAnswer] = useState("");
  const [stopped, setStopped] = useState(false);
  const response = responses[answers.length] ?? null;
  const current = nextFollowUp(response, answers, stopped);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!current || !answer.trim()) return;
    const next = [...answers, { field: current.field, text: answer.trim() }];
    setAnswers(next);
    setAnswer("");
    onSend(next);
  }

  if (!current) return <p>No question</p>;
  return (
    <ClarifyPanel
      followUp={current}
      language={language}
      answer={answer}
      setAnswer={setAnswer}
      onAnswer={submit}
      onSkip={() => setStopped(true)}
    />
  );
}

function answerWith(text: string) {
  fireEvent.change(screen.getByRole("textbox"), { target: { value: text } });
  fireEvent.click(screen.getByRole("button", { name: "Send your answer and update results" }));
}

describe("ClarifyPanel", () => {
  it("shows the round, and sends every answer so far with its field", () => {
    const onSend = vi.fn<(answers: Answer[]) => void>();
    render(
      <Harness
        responses={[
          { clarifying_question: "How old are you?", clarifying_field: "age" },
          { clarifying_question: "Which state do you live in?", clarifying_field: "state" },
          {
            clarifying_question: "What is your income per year?",
            clarifying_field: "annual_income_inr",
          },
          { clarifying_question: "What work do you do?", clarifying_field: "occupation" },
        ]}
        onSend={onSend}
      />,
    );
    expect(screen.getByText("Question 1 of 3")).toBeTruthy();
    expect(screen.getByLabelText("How old are you?")).toBeTruthy();
    answerWith("52");
    expect(screen.getByText("Question 2 of 3")).toBeTruthy();
    answerWith("Telangana");
    expect(screen.getByText("Question 3 of 3")).toBeTruthy();
    answerWith("1.5 lakh");
    expect(screen.getByText("No question")).toBeTruthy(); // a fourth is never shown
    expect(onSend).toHaveBeenLastCalledWith([
      { field: "age", text: "52" },
      { field: "state", text: "Telangana" },
      { field: "annual_income_inr", text: "1.5 lakh" },
    ]);
  });

  it("never shows a question about a field already asked", () => {
    render(
      <Harness
        responses={[
          { clarifying_question: "How old are you?", clarifying_field: "age" },
          { clarifying_question: "How old are you, exactly?", clarifying_field: "age" },
        ]}
        onSend={() => {}}
      />,
    );
    answerWith("about fifty");
    expect(screen.getByText("No question")).toBeTruthy();
  });

  it("Skip stops asking", () => {
    const onSend = vi.fn();
    render(
      <Harness
        responses={[{ clarifying_question: "How old are you?", clarifying_field: "age" }]}
        onSend={onSend}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Skip, and stop asking questions" }));
    expect(screen.getByText("No question")).toBeTruthy();
    expect(onSend).not.toHaveBeenCalled();
  });

  it("won't send an empty answer, and its buttons are 44 px tap targets", () => {
    render(
      <Harness
        responses={[{ clarifying_question: "How old are you?", clarifying_field: "age" }]}
        onSend={() => {}}
      />,
    );
    const send = screen.getByRole("button", {
      name: "Send your answer and update results",
    }) as HTMLButtonElement;
    expect(send.disabled).toBe(true);
    for (const button of screen.getAllByRole("button")) {
      expect(button.className).toMatch(/\bmin-h-11\b/);
    }
  });
});

const INCOME_QUESTION: Asking = {
  clarifying_question: "What is your income per year?",
  clarifying_field: "annual_income_inr",
};

function choice(name: string) {
  return screen.getByRole("button", { name }) as HTMLButtonElement;
}

function box() {
  return screen.getByRole("textbox") as HTMLTextAreaElement;
}

describe("ClarifyPanel income choices", () => {
  it("shows the two choices only for the income question", () => {
    render(
      <Harness
        responses={[{ clarifying_question: "How old are you?", clarifying_field: "age" }]}
        onSend={() => {}}
      />,
    );
    expect(screen.queryByText("Whose income is this?")).toBeNull();
    expect(screen.queryByRole("button", { name: "Whole family's yearly income" })).toBeNull();
  });

  it("puts the chosen words into the box, and sends exactly what the box holds", () => {
    const onSend = vi.fn<(answers: Answer[]) => void>();
    render(<Harness responses={[INCOME_QUESTION]} onSend={onSend} />);
    expect(screen.getByText("Whose income is this?")).toBeTruthy();
    fireEvent.change(box(), { target: { value: "1.5 lakh" } });
    fireEvent.click(choice("Whole family's yearly income"));
    expect(box().value).toBe("family income 1.5 lakh");
    expect(choice("Whole family's yearly income").getAttribute("aria-pressed")).toBe("true");
    expect(choice("Only my own yearly income").getAttribute("aria-pressed")).toBe("false");
    fireEvent.click(screen.getByRole("button", { name: "Send your answer and update results" }));
    expect(onSend).toHaveBeenLastCalledWith([
      { field: "annual_income_inr", text: "family income 1.5 lakh" },
    ]);
  });

  it("switching choice replaces the words instead of adding to them", () => {
    render(<Harness responses={[INCOME_QUESTION]} onSend={() => {}} />);
    fireEvent.click(choice("Only my own yearly income"));
    expect(box().value).toBe("my income ");
    fireEvent.change(box(), { target: { value: "my income 80,000" } });
    fireEvent.click(choice("Whole family's yearly income"));
    expect(box().value).toBe("family income 80,000");
  });

  it("won't send the words alone, with no amount", () => {
    render(<Harness responses={[INCOME_QUESTION]} onSend={() => {}} />);
    fireEvent.click(choice("Whole family's yearly income"));
    const send = screen.getByRole("button", { name: "Send your answer and update results" });
    expect((send as HTMLButtonElement).disabled).toBe(true);
    fireEvent.change(box(), { target: { value: "family income 2 lakh" } });
    expect((send as HTMLButtonElement).disabled).toBe(false);
  });

  it("shows the choices in the search's language", () => {
    const onSend = vi.fn<(answers: Answer[]) => void>();
    render(<Harness responses={[INCOME_QUESTION]} onSend={onSend} language="Hindi" />);
    expect(screen.getByText("यह किसकी आय है?")).toBeTruthy();
    fireEvent.change(box(), { target: { value: "1.5 लाख" } });
    fireEvent.click(choice("पूरे परिवार की सालाना आय"));
    expect(box().value).toBe("परिवार की आय 1.5 लाख");
    cleanup();
    render(<Harness responses={[INCOME_QUESTION]} onSend={onSend} language="Telugu" />);
    fireEvent.click(choice("నా ఒక్కరి వార్షిక ఆదాయం మాత్రమే"));
    expect(box().value).toBe("నా ఆదాయం ");
  });

  it("its choices are 44 px tap targets too", () => {
    render(<Harness responses={[INCOME_QUESTION]} onSend={() => {}} />);
    for (const button of screen.getAllByRole("button")) {
      expect(button.className).toMatch(/\bmin-h-11\b/);
    }
  });
});
