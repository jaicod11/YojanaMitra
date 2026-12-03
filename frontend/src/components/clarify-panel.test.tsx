// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState, type FormEvent } from "react";
import { act } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ClarifyPanel } from "@/components/clarify-panel";
import { nextFollowUp, type Answer } from "@/lib/follow-up";
import { I18nProvider, LOCALES, translate } from "@/lib/i18n";
import incomeTable from "@/lib/income-basis.json";
import { LANGUAGE_CODES, type Language, type MatchResponse } from "@/lib/scheme-matches";
import { FakeRecognition, installRecognition, removeRecognition } from "@/test/fake-speech";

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

  it("labels the choices in the UI language, and puts in the search language's words", () => {
    const onSend = vi.fn<(answers: Answer[]) => void>();
    // UI and search both Hindi.
    render(
      <I18nProvider locale="hi">
        <Harness responses={[INCOME_QUESTION]} onSend={onSend} language="Hindi" />
      </I18nProvider>,
    );
    expect(screen.getByText("यह किसकी आय है?")).toBeTruthy();
    fireEvent.change(box(), { target: { value: "1.5 लाख" } });
    fireEvent.click(choice("पूरे परिवार की सालाना आय"));
    expect(box().value).toBe("परिवार की आय 1.5 लाख");
    cleanup();
    // UI and search both Telugu.
    render(
      <I18nProvider locale="te">
        <Harness responses={[INCOME_QUESTION]} onSend={onSend} language="Telugu" />
      </I18nProvider>,
    );
    fireEvent.click(choice("నా ఒక్కరి వార్షిక ఆదాయం మాత్రమే"));
    expect(box().value).toBe("నా ఆదాయం ");
    cleanup();
    // UI switched to English after a Hindi search: English labels, Hindi words.
    render(<Harness responses={[INCOME_QUESTION]} onSend={onSend} language="Hindi" />);
    expect(screen.getByText("Whose income is this?")).toBeTruthy();
    fireEvent.click(choice("Whole family's yearly income"));
    expect(box().value).toBe("परिवार की आय ");
  });

  // The matcher reads the basis from these exact words (income-basis.json;
  // tests/backend/test_income_basis.py), so whatever the UI language, each
  // button sends its search language's words, character for character.
  it.each(
    LOCALES.flatMap((ui) =>
      (["English", "Hindi", "Telugu"] as const).map((search) => [ui, search] as const),
    ),
  )("UI %s, search %s: each button sends the exact matcher words", (ui, search) => {
    const words = incomeTable.languages[LANGUAGE_CODES[search]];
    const labels = incomeTable.languages[ui];
    for (const basis of ["family", "individual"] as const) {
      const onSend = vi.fn<(answers: Answer[]) => void>();
      render(
        <I18nProvider locale={ui}>
          <Harness responses={[INCOME_QUESTION]} onSend={onSend} language={search} />
        </I18nProvider>,
      );
      fireEvent.click(choice(labels[basis].label));
      fireEvent.change(box(), { target: { value: `${box().value}150000` } });
      fireEvent.click(screen.getByRole("button", { name: translate(ui, "clarify.sendAria") }));
      expect(onSend).toHaveBeenLastCalledWith([
        { field: "annual_income_inr", text: `${words[basis].words} 150000` },
      ]);
      cleanup();
    }
  });

  it("its choices are 44 px tap targets too", () => {
    render(<Harness responses={[INCOME_QUESTION]} onSend={() => {}} />);
    for (const button of screen.getAllByRole("button")) {
      expect(button.className).toMatch(/\bmin-h-11\b/);
    }
  });
});

describe("ClarifyPanel voice input", () => {
  afterEach(removeRecognition);

  const QUESTIONS: Asking[] = [
    { clarifying_question: "How old are you?", clarifying_field: "age" },
    INCOME_QUESTION,
  ];

  it("has no microphone where the browser has no speech recognition", () => {
    render(<Harness responses={QUESTIONS} onSend={() => {}} />);
    expect(screen.queryByRole("button", { name: "Start voice input" })).toBeNull();
  });

  it("sending the answer releases the microphone, even with the panel still on screen", () => {
    installRecognition();
    const onSend = vi.fn<(answers: Answer[]) => void>();
    render(<Harness responses={QUESTIONS} onSend={onSend} language="Hindi" />);
    fireEvent.click(screen.getByRole("button", { name: "Start voice input" }));
    const recognizer = FakeRecognition.last();
    expect(recognizer.lang).toBe("hi-IN");
    act(() => recognizer.result([["52", true]]));
    expect(box().value).toBe("52");
    fireEvent.click(screen.getByRole("button", { name: "Send your answer and update results" }));
    expect(recognizer.aborts).toBe(1);
    expect(FakeRecognition.micOn()).toBe(false);
    expect(onSend).toHaveBeenLastCalledWith([{ field: "age", text: "52" }]);
    // The next question: the microphone is off and ready again.
    expect(screen.getByText(/^Question 2 of/)).toBeTruthy();
    expect(
      screen.getByRole("button", { name: "Start voice input" }).getAttribute("aria-pressed"),
    ).toBe("false");
  });

  it("the number hint belongs to the answer said by voice, not to the next question", () => {
    installRecognition();
    render(<Harness responses={QUESTIONS} onSend={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "Start voice input" }));
    act(() => FakeRecognition.last().result([["fifty two", true]]));
    const hint =
      "Please type the number in digits (for example 52): a number in words can’t be read.";
    expect(screen.getByText(hint)).toBeTruthy();
    fireEvent.change(box(), { target: { value: "52" } });
    fireEvent.click(screen.getByRole("button", { name: "Send your answer and update results" }));
    // Typed words for the income question get no voice hint.
    fireEvent.change(box(), { target: { value: "two lakh" } });
    expect(screen.queryByText(hint)).toBeNull();
  });

  it("the microphone is a 44 px button too", () => {
    installRecognition();
    render(<Harness responses={QUESTIONS} onSend={() => {}} />);
    expect(screen.getByRole("button", { name: "Start voice input" }).className).toMatch(
      /\bsize-11\b/,
    );
  });
});
