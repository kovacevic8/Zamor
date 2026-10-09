"use client";

import { cn } from "@/lib/cn";
import { useSpeechRecognition } from "./useSpeechRecognition";

type MicButtonProps = {
  onStart?: () => void;
  onTranscript: (transcript: string) => void;
  className?: string;
  /** Id of the element that explains where dictated audio goes (the privacy hint). */
  "aria-describedby"?: string;
};

/** Dictation toggle. Renders nothing when the browser has no Web Speech API. */
export function MicButton({
  onStart,
  onTranscript,
  className,
  "aria-describedby": describedBy,
}: MicButtonProps) {
  const { supported, listening, toggle } = useSpeechRecognition({ onStart, onTranscript });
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
          "inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-full border transition-colors",
          listening
            ? "border-primary bg-primary text-primary-foreground"
            : "border-border bg-surface text-foreground hover:bg-surface-muted",
        )}
      >
        <svg
          viewBox="0 0 24 24"
          className="h-6 w-6"
          fill="none"
          stroke="currentColor"
          strokeWidth={2}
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
    </div>
  );
}
