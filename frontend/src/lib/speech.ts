/**
 * Minimal typing for the Web Speech API (`SpeechRecognition`), which lib.dom does not declare.
 * Only the members the mic button uses. Availability is checked at runtime; the button is not
 * rendered when the browser has no implementation.
 */

export interface SpeechRecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: { error?: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}

export interface SpeechRecognitionEventLike {
  resultIndex: number;
  results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }>;
}

export type SpeechRecognitionCtor = new () => SpeechRecognitionLike;

type SpeechWindow = Window & {
  SpeechRecognition?: SpeechRecognitionCtor;
  webkitSpeechRecognition?: SpeechRecognitionCtor;
};

/** The constructor when the browser supports dictation, else null. Safe to call on the server. */
export function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  if (typeof window === "undefined") return null;
  const w = window as SpeechWindow;
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

/** Joins every result's best alternative in order: final and interim text together. */
export function transcriptFrom(results: SpeechRecognitionEventLike["results"]): string {
  const parts: string[] = [];
  for (let i = 0; i < results.length; i += 1) {
    const result = results[i];
    const alternative = result?.[0];
    if (alternative?.transcript) parts.push(alternative.transcript.trim());
  }
  return parts.filter((part) => part.length > 0).join(" ");
}
