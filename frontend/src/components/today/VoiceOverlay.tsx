"use client";

import { useEffect, useRef } from "react";
import { AssistantWave } from "@/components/ask/AssistantWave";
import { APP_NAME } from "@/lib/brand";

export const VOICE_TITLE = "Voice";
export const VOICE_LISTENING = "Listening";
export const VOICE_PROMPT = "Say what you did.";
export const VOICE_PROMPT_HINT = "For example: “90 minutes of tennis, lots of serves, felt like a 7.”";
export const VOICE_PRIVACY = `Your phone or browser turns the audio into text. ${APP_NAME} only gets the text.`;
export const VOICE_DONE = "Done";
export const VOICE_EDIT = "Edit as text";

type VoiceOverlayProps = {
  /** Everything heard so far (and anything typed before the mic was started). */
  text: string;
  /** Stop listening and carry on with what was said (`doneLabel`). */
  onDone: () => void;
  /** Stop listening and go back to the text box to change it by hand. */
  onEdit: () => void;
  doneLabel?: string;
  prompt?: string;
  hint?: string;
};

/**
 * The listening screen (after the VITAL assistant and its wave): while the microphone is on,
 * the app steps back behind a dark veil, the wave moves with the voice and the words appear
 * large as they are heard. Two ways out: Done (use what was said) or Edit as text (the same
 * words in the text box, to change by hand). Escape is Edit as text. A dialog: focus starts on
 * Done and stays inside. The "Listening" status itself is announced by the mic button.
 */
export function VoiceOverlay({ text, onDone, onEdit, doneLabel = VOICE_DONE, prompt = VOICE_PROMPT, hint = VOICE_PROMPT_HINT }: VoiceOverlayProps) {
  const doneRef = useRef<HTMLButtonElement>(null);
  const editRef = useRef<HTMLButtonElement>(null);
  const heard = text.trim();

  useEffect(() => {
    doneRef.current?.focus();
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previousOverflow;
    };
  }, []);

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={VOICE_TITLE}
      className="app-voice fixed inset-0 z-40 flex flex-col px-6 pt-[calc(var(--safe-top)+1.5rem)] pb-[calc(var(--safe-bottom)+1.75rem)]"
      data-testid="voice-overlay"
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          event.stopPropagation();
          onEdit();
        }
        if (event.key === "Tab") {
          // Two controls: keep focus between them.
          event.preventDefault();
          (document.activeElement === doneRef.current ? editRef.current : doneRef.current)?.focus();
        }
      }}
    >
      <p className="flex items-center justify-center gap-2 font-mono text-[10.5px] tracking-[.12em] text-muted uppercase" aria-hidden="true">
        <span className="app-voice-dot h-1.5 w-1.5 rounded-full bg-accent" />
        {VOICE_LISTENING}
      </p>
      {/* Where the audio goes, said where the microphone is on (the full note is in Detailed). */}
      <p className="mx-auto mt-2 max-w-xs text-center text-xs text-muted">{VOICE_PRIVACY}</p>

      <div className="mx-auto flex w-full max-w-xl flex-1 flex-col items-center justify-center gap-3 overflow-hidden text-center">
        {heard.length > 0 ? (
          <p className="app-voice-text max-h-full overflow-y-auto text-[28px] leading-[1.25] font-light tracking-[-0.035em] lg:text-[36px]" data-testid="voice-text">
            {heard}
            <span aria-hidden="true" className="app-voice-caret" />
          </p>
        ) : (
          <>
            <p className="text-[28px] leading-[1.2] font-light tracking-[-0.035em] lg:text-[36px]">{prompt}</p>
            <p className="max-w-sm text-[15px] text-muted">{hint}</p>
          </>
        )}
      </div>

      <AssistantWave state="listening" live height={150} className="mx-auto max-w-xl" />

      <div className="mx-auto mt-6 flex w-full max-w-sm items-center gap-3">
        <button
          ref={editRef}
          type="button"
          onClick={onEdit}
          className="inline-flex min-h-14 flex-1 items-center justify-center rounded-full border border-white/20 px-5 text-[15px] text-foreground hover:border-white/40"
        >
          {VOICE_EDIT}
        </button>
        <button
          ref={doneRef}
          type="button"
          onClick={onDone}
          className="inline-flex min-h-14 flex-1 items-center justify-center gap-2 rounded-full bg-primary px-5 text-[15px] font-medium text-primary-foreground hover:bg-primary-strong"
        >
          {doneLabel}
          <span aria-hidden="true">&rarr;</span>
        </button>
      </div>
    </div>
  );
}
