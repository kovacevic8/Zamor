import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { runAxe } from "@/test/axe";
import type { SpeechRecognitionEventLike, SpeechRecognitionLike } from "@/lib/speech";
import { LogComposer, VOICE_DONE_PARSE } from "./LogComposer";
import { VOICE_EDIT, VOICE_PROMPT, VoiceOverlay } from "./VoiceOverlay";

class FakeRecognition implements SpeechRecognitionLike {
  static last: FakeRecognition | null = null;
  lang = "";
  continuous = false;
  interimResults = false;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null = null;
  onerror: ((event: { error?: string }) => void) | null = null;
  onend: (() => void) | null = null;
  constructor() {
    FakeRecognition.last = this;
  }
  start() {}
  stop() {
    this.onend?.();
  }
  abort() {}
  say(text: string) {
    this.onresult?.({ resultIndex: 0, results: [Object.assign([{ transcript: text }], { isFinal: false })] });
  }
}

function Harness({ onParse }: { onParse: () => void }) {
  const [text, setText] = useState("");
  return (
    <LogComposer text={text} onTextChange={setText} sessionDate="2026-12-01" onSessionDateChange={() => {}} parsing={false} onParse={onParse} />
  );
}

describe("VoiceOverlay", () => {
  afterEach(() => {
    delete (window as unknown as { SpeechRecognition?: unknown }).SpeechRecognition;
    FakeRecognition.last = null;
  });

  it("is a dialog that shows the prompt, then the words as they are heard", () => {
    const { rerender } = render(<VoiceOverlay text="" onDone={() => {}} onEdit={() => {}} />);
    const dialog = screen.getByRole("dialog", { name: "Voice" });
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(screen.getByText(VOICE_PROMPT)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Done/ })).toHaveFocus();

    rerender(<VoiceOverlay text="90 minutes of tennis" onDone={() => {}} onEdit={() => {}} />);
    expect(screen.getByTestId("voice-text")).toHaveTextContent("90 minutes of tennis");
    expect(screen.queryByText(VOICE_PROMPT)).toBeNull();
  });

  it("Escape and Edit as text both go back to the text; Tab stays inside", async () => {
    const onEdit = vi.fn();
    render(<VoiceOverlay text="hello" onDone={() => {}} onEdit={onEdit} />);
    const user = userEvent.setup();
    await user.keyboard("{Tab}");
    expect(screen.getByRole("button", { name: VOICE_EDIT })).toHaveFocus();
    await user.keyboard("{Tab}");
    expect(screen.getByRole("button", { name: /^Done/ })).toHaveFocus();
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: VOICE_EDIT }));
    expect(onEdit).toHaveBeenCalledTimes(2);
  });

  it("has no accessibility violations", async () => {
    const { container } = render(<VoiceOverlay text="Easy 45 minute run" onDone={() => {}} onEdit={() => {}} />);
    expect(await runAxe(container)).toHaveNoViolations();
  });

  it("in the composer: the mic opens it, speech fills the box, Review stops the mic and parses", async () => {
    (window as unknown as { SpeechRecognition: unknown }).SpeechRecognition = FakeRecognition;
    const onParse = vi.fn();
    render(<Harness onParse={onParse} />);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "Start dictation" }));
    expect(screen.getByRole("dialog", { name: "Voice" })).toBeInTheDocument();
    const { act } = await import("@testing-library/react");
    act(() => FakeRecognition.last?.say("two hours of tennis"));
    expect(screen.getByTestId("voice-text")).toHaveTextContent("two hours of tennis");
    expect(screen.getByRole("textbox", { name: /what did you do today/i })).toHaveValue("two hours of tennis");

    await user.click(screen.getByRole("button", { name: new RegExp(`^${VOICE_DONE_PARSE}`) }));
    expect(screen.queryByRole("dialog", { name: "Voice" })).toBeNull();
    expect(onParse).toHaveBeenCalledTimes(1);
  });

  it("in the composer: Edit as text keeps the words and does not parse", async () => {
    (window as unknown as { SpeechRecognition: unknown }).SpeechRecognition = FakeRecognition;
    const onParse = vi.fn();
    render(<Harness onParse={onParse} />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Start dictation" }));
    const { act } = await import("@testing-library/react");
    act(() => FakeRecognition.last?.say("easy run"));
    await user.click(screen.getByRole("button", { name: VOICE_EDIT }));
    expect(screen.queryByRole("dialog", { name: "Voice" })).toBeNull();
    expect(screen.getByRole("textbox", { name: /what did you do today/i })).toHaveValue("easy run");
    expect(onParse).not.toHaveBeenCalled();
  });
});
