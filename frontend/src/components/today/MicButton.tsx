"use client";

import { useEffect } from "react";
import { cn } from "@/lib/cn";
import { useSpeechRecognition } from "./useSpeechRecognition";
import { VoiceOverlay } from "./VoiceOverlay";

type MicButtonProps = {
  onStart?: () => void;
  onTranscript: (transcript: string) => void;
  className?: string;
  /** Id of the element that explains where dictated audio goes (the privacy hint). */
  "aria-describedby"?: string;
  /**
   * With `voice`, the listening screen (`VoiceOverlay`) covers the app while the mic is on:
   * `text` is what it shows, `onDone` runs after the mic stops when the athlete taps Done.
   */
  voice?: { text: string; onDone: () => void; doneLabel?: string; prompt?: string; hint?: string };
  /** Told when the microphone turns on and off (the log dock hides its launcher behind the listening screen). */
  onListeningChange?: (listening: boolean) => void;
};

/** Dictation toggle. Renders nothing when the browser has no Web Speech API. */
export function MicButton({
  onStart,
  onTranscript,
  className,
  "aria-describedby": describedBy,
  voice,
  onListeningChange,
}: MicButtonProps) {
  const { supported, listening, toggle, stop } = useSpeechRecognition({ onStart, onTranscript });
  useEffect(() => {
    onListeningChange?.(listening);
  }, [listening, onListeningChange]);
  if (!supported) return null;

  return (
    <div className={cn("flex items-center gap-2", className)}>
      <button
        type="button"
        onClick={toggle}
        aria-pressed={listening}
        aria-label={listening ? "Stop dictation" : "Start dictation"}
        aria-describedby={describedBy}
        className={cn(
          "app-mic inline-flex h-14 w-14 shrink-0 items-center justify-center rounded-full border transition-colors",
          listening
            ? "border-primary bg-primary text-primary-foreground"
            : "border-transparent bg-accent text-accent-foreground hover:brightness-105",
        )}
      >
        <svg
          viewBox="0 0 24 24"
          className="h-[22px] w-[22px]"
          fill="none"
          stroke="currentColor"
          strokeWidth={1.8}
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
          focusable="false"
        >
          <rect x="9" y="3" width="6" height="11" rx="3" />
          <path d="M5 11a7 7 0 0 0 14 0" />
          <path d="M12 18v3" />
        </svg>
      </button>
      <span role="status" className="text-sm text-muted">
        {listening ? "Listening… tap to stop." : null}
      </span>
      {listening && voice ? (
        <VoiceOverlay
          text={voice.text}
          doneLabel={voice.doneLabel}
          prompt={voice.prompt}
          hint={voice.hint}
          onEdit={stop}
          onDone={() => {
            stop();
            voice.onDone();
          }}
        />
      ) : null}
    </div>
  );
}
