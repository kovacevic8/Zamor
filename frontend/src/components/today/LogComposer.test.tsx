import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { SpeechRecognitionEventLike, SpeechRecognitionLike } from "@/lib/speech";
import { DICTATION_PRIVACY_HINT, DICTATION_PRIVACY_SUMMARY, LogComposer, joinDictation } from "./LogComposer";

/** A controllable stand-in for the browser's SpeechRecognition. */
class FakeRecognition implements SpeechRecognitionLike {
  static instances: FakeRecognition[] = [];
  lang = "";
  continuous = false;
  interimResults = false;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null = null;
  onerror: ((event: { error?: string }) => void) | null = null;
  onend: (() => void) | null = null;
  started = false;
  stopped = false;

  constructor() {
    FakeRecognition.instances.push(this);
  }

  start() {
    this.started = true;
  }

  stop() {
    this.stopped = true;
    this.onend?.();
  }

  abort() {
    this.onend?.();
  }

  emit(transcripts: string[], isFinal = false) {
    const results = transcripts.map((transcript) =>
      Object.assign([{ transcript }], { isFinal }),
    );
    this.onresult?.({ resultIndex: 0, results });
  }
}

function Harness({ initial = "" }: { initial?: string }) {
  const [text, setText] = React.useState(initial);
  return (
    <LogComposer
      text={text}
      onTextChange={setText}
      sessionDate="2026-09-28"
      onSessionDateChange={() => {}}
      parsing={false}
      onParse={() => {}}
    />
  );
}

import React from "react";

describe("joinDictation", () => {
  it("appends to the text that was there when the mic started", () => {
    expect(joinDictation("", "45 min rallying")).toBe("45 min rallying");
    expect(joinDictation("Morning:  ", "45 min rallying")).toBe("Morning: 45 min rallying");
    expect(joinDictation("Morning", "")).toBe("Morning");
  });
});

describe("LogComposer dictation", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    FakeRecognition.instances = [];
  });

  it("hides the mic button and the dictation privacy hint when the browser has no Web Speech API", () => {
    render(<Harness />);
    expect(screen.queryByRole("button", { name: /dictation/i })).not.toBeInTheDocument();
    expect(screen.queryByText(DICTATION_PRIVACY_HINT)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Parse" })).toBeDisabled();
  });

  it("shows the dictation privacy hint whenever the mic is shown and links it to the mic button", async () => {
    vi.stubGlobal("SpeechRecognition", FakeRecognition);
    render(<Harness />);

    const hint = screen.getByText(DICTATION_PRIVACY_HINT);
    expect(hint).toBeInTheDocument();
    // The key fact is on screen before the mic is tapped; the full text is one tap away.
    const summary = screen.getByText(DICTATION_PRIVACY_SUMMARY);
    expect(summary).toBeVisible();
    await userEvent.setup().click(summary);
    expect(hint).toBeVisible();
    expect(screen.getByRole("button", { name: "Start dictation" })).toHaveAccessibleDescription(
      DICTATION_PRIVACY_HINT,
    );
    // Plain wording: the hint explains where audio goes without alarm or medical framing.
    expect(hint.textContent).toMatch(/browser may send audio to its speech provider/);
    expect(hint.textContent).toMatch(/Only the text in this box is sent to Zamor/);
    expect(hint.textContent).not.toMatch(/risk|injur|load/i);
  });

  it("shows the mic when SpeechRecognition exists and appends interim then final results", async () => {
    vi.stubGlobal("SpeechRecognition", FakeRecognition);
    const user = userEvent.setup();
    render(<Harness initial="Morning:" />);

    const mic = screen.getByRole("button", { name: "Start dictation" });
    expect(mic).toHaveAttribute("aria-pressed", "false");

    await user.click(mic);
    const recognition = FakeRecognition.instances[0]!;
    expect(recognition.started).toBe(true);
    expect(recognition.continuous).toBe(true);
    expect(recognition.interimResults).toBe(true);
    expect(screen.getByRole("button", { name: "Stop dictation" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("status")).toHaveTextContent("Listening");

    act(() => recognition.emit(["45 min"]));
    expect(screen.getByLabelText("What did you do today?")).toHaveValue("Morning: 45 min");
    act(() => recognition.emit(["45 min rallying", "felt good"], true));
    expect(screen.getByLabelText("What did you do today?")).toHaveValue("Morning: 45 min rallying felt good");

    act(() => recognition.onend?.());
    expect(screen.getByRole("button", { name: "Start dictation" })).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByRole("status")).toBeEmptyDOMElement();
  });

  it("falls back to the webkit-prefixed constructor and stops on tap", async () => {
    vi.stubGlobal("webkitSpeechRecognition", FakeRecognition);
    const user = userEvent.setup();
    render(<Harness />);

    await user.click(screen.getByRole("button", { name: "Start dictation" }));
    await user.click(screen.getByRole("button", { name: "Stop dictation" }));

    expect(FakeRecognition.instances[0]!.stopped).toBe(true);
    expect(screen.getByRole("button", { name: "Start dictation" })).toBeInTheDocument();
  });

  it("stops listening when recognition reports an error", async () => {
    vi.stubGlobal("SpeechRecognition", FakeRecognition);
    const user = userEvent.setup();
    render(<Harness />);

    await user.click(screen.getByRole("button", { name: "Start dictation" }));
    act(() => FakeRecognition.instances[0]!.onerror?.({ error: "not-allowed" }));

    expect(screen.getByRole("button", { name: "Start dictation" })).toHaveAttribute("aria-pressed", "false");
  });
});
