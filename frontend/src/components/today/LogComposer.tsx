"use client";

import { useRef, type FormEvent, type ReactNode } from "react";
import { Button, InfoDisclosure, Input, TextArea } from "@/components/ui";
import { APP_NAME } from "@/lib/brand";
import { ComposerChips } from "./ComposerChips";
import { MicButton } from "./MicButton";
import { useDictationSupported } from "./useSpeechRecognition";

export const LOG_LABEL = "What did you do today?";
export const LOG_PLACEHOLDER =
  "e.g. 90 min on clay, side to side drills, then 3x8 squats at 60 kg";
export const LOG_MAX_CHARS = 4000;
/** The textarea's id; the Today screen focuses it when opened at `#log`. */
export const LOG_TEXT_ID = "log-text";

/**
 * Shown whenever the mic is available. Dictation runs through the browser's Web Speech API,
 * and Chrome, Edge and Safari send the audio to the browser vendor's speech service; the
 * athlete should know that before tapping the mic. Zamor itself only ever receives text.
 */
export const DICTATION_PRIVACY_HINT = `Dictation uses your browser's speech recognition, so your browser may send audio to its speech provider to turn it into text. Only the text in this box is sent to ${APP_NAME}, and only when you tap Parse or answer a follow-up question.`;

/**
 * The always-visible summary of the hint above (the disclosure's own line), so the key fact is on
 * screen before the mic is tapped; the full text is one tap away and is the mic's description.
 */
export const DICTATION_PRIVACY_SUMMARY = "Dictation may send audio to your browser's speech provider";

const DICTATION_HINT_ID = "log-dictation-hint";
const PAUSED_NOTE_ID = "log-parse-paused-note";

/** Appends a dictation transcript to what was in the box when the mic was started. */
export function joinDictation(base: string, transcript: string): string {
  const trimmedBase = base.replace(/\s+$/, "");
  if (trimmedBase.length === 0) return transcript;
  if (transcript.length === 0) return trimmedBase;
  return `${trimmedBase} ${transcript}`;
}

type LogComposerProps = {
  text: string;
  onTextChange: (text: string) => void;
  sessionDate: string;
  onSessionDateChange: (date: string) => void;
  parsing: boolean;
  /** The parse limit is reached: Parse (and "Same as last time") wait; the text stays editable. */
  parsePaused?: boolean;
  /** Shown under the disabled Parse button while `parsePaused`. */
  pausedNote?: string;
  error?: ReactNode;
  onParse: () => void;
  /** The most recent saved phrases for the chip row (Phase 3); the row is hidden without `onSameAsLastTime`. */
  phrases?: readonly string[];
  /** "Same as last time": the parent sends that text straight away. */
  onSameAsLastTime?: () => void;
};

/**
 * The primary input: the quick-log chips, a big text box, dictation, an optional date and one
 * "Parse" button.
 */
export function LogComposer({
  text,
  onTextChange,
  sessionDate,
  onSessionDateChange,
  parsing,
  parsePaused = false,
  pausedNote,
  error,
  onParse,
  phrases = [],
  onSameAsLastTime,
}: LogComposerProps) {
  const dictationBase = useRef("");
  const dictationSupported = useDictationSupported();
  const canParse = text.trim().length > 0 && !parsing && !parsePaused;
  const showPausedNote = parsePaused && pausedNote !== undefined && pausedNote.length > 0;

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (canParse) onParse();
  }

  return (
    <form noValidate onSubmit={handleSubmit} className="flex flex-col gap-3">
      {onSameAsLastTime ? (
        <ComposerChips
          phrases={phrases}
          disabled={parsing}
          sendDisabled={parsePaused}
          onSameAsLastTime={onSameAsLastTime}
          onInsertPhrase={(phrase) => onTextChange(joinDictation(text, phrase))}
        />
      ) : null}
      <TextArea
        id={LOG_TEXT_ID}
        name="text"
        label={LOG_LABEL}
        labelHidden
        rows={4}
        maxLength={LOG_MAX_CHARS}
        placeholder={LOG_PLACEHOLDER}
        autoCapitalize="sentences"
        enterKeyHint="done"
        value={text}
        onChange={(event) => onTextChange(event.target.value)}
        className="min-h-32 text-base"
      />
      <div className="flex items-end justify-between gap-3">
        <Input
          id="log-date"
          name="session_date"
          type="date"
          label="Date"
          value={sessionDate}
          onChange={(event) => onSessionDateChange(event.target.value)}
          className="w-full"
        />
        <MicButton
          className="pb-0.5"
          aria-describedby={dictationSupported ? DICTATION_HINT_ID : undefined}
          onStart={() => {
            dictationBase.current = text;
          }}
          onTranscript={(transcript) => onTextChange(joinDictation(dictationBase.current, transcript))}
        />
      </div>
      {dictationSupported ? (
        <InfoDisclosure summary={DICTATION_PRIVACY_SUMMARY} className="-mt-2" data-testid="dictation-disclosure">
          <p id={DICTATION_HINT_ID}>{DICTATION_PRIVACY_HINT}</p>
        </InfoDisclosure>
      ) : null}
      {error}
      <Button
        type="submit"
        fullWidth
        loading={parsing}
        disabled={!canParse}
        aria-describedby={showPausedNote ? PAUSED_NOTE_ID : undefined}
      >
        Parse
      </Button>
      {showPausedNote ? (
        <p id={PAUSED_NOTE_ID} className="text-sm text-muted">
          {pausedNote}
        </p>
      ) : null}
    </form>
  );
}
