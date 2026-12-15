"use client";

import { useRef, type FormEvent, type ReactNode } from "react";
import { Button, Input, TextArea } from "@/components/ui";
import type { Sport } from "@/lib/api/types";
import { APP_NAME } from "@/lib/brand";
import { FALLBACK_SPORTS, logPlaceholder } from "@/lib/sport/examples";
import { ComposerChips } from "./ComposerChips";
import { MicButton } from "./MicButton";
import { isNativeSpeech } from "@/lib/speech";
import { useDictationSupported } from "./useSpeechRecognition";

export const LOG_LABEL = "What did you do today?";
/**
 * The placeholder without a profile (Phase 7: `logPlaceholder(sports)` picks examples from the
 * athlete's own sports; this one uses the strength fallback).
 */
export const LOG_PLACEHOLDER = logPlaceholder(FALLBACK_SPORTS);
export const LOG_MAX_CHARS = 4000;
/** The textarea's id; the log dock focuses it when it opens. */
export const LOG_TEXT_ID = "log-text";

/**
 * Shown whenever the mic is available (Detailed; the mic's accessible description in both
 * views). Dictation runs through the browser's Web Speech API, and Chrome, Edge and Safari send
 * the audio to the browser vendor's speech service; the athlete should know that before tapping
 * the mic. Zamor itself only ever receives text. Tightened to two short sentences on 2026-12-03.
 */
export const DICTATION_PRIVACY_HINT = `Your browser may send audio to its speech provider. ${APP_NAME} only gets the text.`;

/** Inside the iPhone app the phone's own speech recognition is used (`ios/Zamor/SpeechBridge.swift`). */
export const DICTATION_PRIVACY_HINT_APP = `Your iPhone, or Apple, turns the audio into text. ${APP_NAME} only gets the text.`;
/** The Done button of the listening screen: straight to the review of what was understood. */
export const VOICE_DONE_PARSE = "Review";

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
  /** Phase 7: the athlete's sports, main sport first; the placeholder shows their examples. */
  sports?: readonly Sport[];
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
  /** Told when dictation starts and stops (see `MicButton`). */
  onListeningChange?: (listening: boolean) => void;
};

/**
 * The primary input: the quick-log chips, a big text box, dictation, an optional date and one
 * "Parse" button.
 */
export function LogComposer({
  text,
  onTextChange,
  sports = FALLBACK_SPORTS,
  sessionDate,
  onSessionDateChange,
  parsing,
  parsePaused = false,
  pausedNote,
  error,
  onParse,
  phrases = [],
  onSameAsLastTime,
  onListeningChange,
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
    <form noValidate onSubmit={handleSubmit} className="flex flex-col gap-4">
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
        rows={5}
        maxLength={LOG_MAX_CHARS}
        placeholder={logPlaceholder(sports)}
        autoCapitalize="sentences"
        enterKeyHint="done"
        value={text}
        onChange={(event) => onTextChange(event.target.value)}
        className="app-compose-input min-h-28 text-base"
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
          onListeningChange={onListeningChange}
          aria-describedby={dictationSupported ? DICTATION_HINT_ID : undefined}
          onStart={() => {
            dictationBase.current = text;
          }}
          onTranscript={(transcript) => onTextChange(joinDictation(dictationBase.current, transcript))}
          voice={{
            text,
            doneLabel: VOICE_DONE_PARSE,
            // Done hands what was said to the same Parse as the button: reviewed before saving.
            onDone: () => {
              if (text.trim().length > 0 && !parsing && !parsePaused) onParse();
            },
          }}
        />
      </div>
      {dictationSupported ? (
        <p id={DICTATION_HINT_ID} className="app-detail-only text-xs text-muted">
          {isNativeSpeech() ? DICTATION_PRIVACY_HINT_APP : DICTATION_PRIVACY_HINT}
        </p>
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
