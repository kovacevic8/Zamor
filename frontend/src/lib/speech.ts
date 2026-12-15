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

/**
 * The Zamor iPhone app has no Web Speech API in its web view; it offers the phone's own speech
 * recognition through a message handler instead (`ios/Zamor/SpeechBridge.swift`). Messages to
 * the app: `{ action: "start", lang }`, `{ action: "stop" }`, `{ action: "cancel" }`. Events
 * back, through `window.__zamorSpeech(event)`: the text heard so far, the input level 0..1,
 * an error, the end.
 */
export type NativeSpeechEvent =
  | { type: "partial" | "final"; text: string }
  | { type: "level"; level: number }
  | { type: "error"; message?: string }
  | { type: "end" };

type NativeSpeechHandler = { postMessage: (message: { action: "start" | "stop" | "cancel"; lang?: string }) => void };

type SpeechWindow = Window & {
  SpeechRecognition?: SpeechRecognitionCtor;
  webkitSpeechRecognition?: SpeechRecognitionCtor;
  webkit?: { messageHandlers?: { zamorSpeech?: NativeSpeechHandler } };
  __zamorSpeech?: (event: NativeSpeechEvent) => void;
};

function nativeSpeechHandler(): NativeSpeechHandler | null {
  if (typeof window === "undefined") return null;
  return (window as SpeechWindow).webkit?.messageHandlers?.zamorSpeech ?? null;
}

/** True inside the Zamor iPhone app, where dictation is the phone's own speech recognition. */
export function isNativeSpeech(): boolean {
  return nativeSpeechHandler() !== null;
}

/*
 * How loud the voice is right now, 0..1, for the listening wave. The iPhone app reports the
 * microphone level; a browser's Web Speech API reports none, so each new piece of transcript
 * counts as a short burst instead. The value fades by itself when nothing arrives.
 */
let speechLevel = 0;
let speechLevelAt = 0;

export function setSpeechLevel(level: number): void {
  speechLevel = Math.max(0, Math.min(1, level));
  speechLevelAt = Date.now();
}

export function currentSpeechLevel(): number {
  const age = (Date.now() - speechLevelAt) / 1000;
  return age > 1.2 ? 0 : speechLevel * Math.max(0, 1 - age / 1.2);
}

let activeNative: NativeSpeechRecognition | null = null;
function activate(recognition: NativeSpeechRecognition | null): void {
  activeNative = recognition;
}

/** The phone's speech recognition, shaped like the Web Speech API so one hook drives both. */
class NativeSpeechRecognition implements SpeechRecognitionLike {
  lang = "en-US";
  continuous = true;
  interimResults = true;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null = null;
  onerror: ((event: { error?: string }) => void) | null = null;
  onend: (() => void) | null = null;

  start(): void {
    const handler = nativeSpeechHandler();
    if (!handler) throw new Error("speech recognition is not available");
    activate(this);
    (window as SpeechWindow).__zamorSpeech = (event) => activeNative?.handle(event);
    handler.postMessage({ action: "start", lang: this.lang });
  }

  stop(): void {
    nativeSpeechHandler()?.postMessage({ action: "stop" });
  }

  abort(): void {
    nativeSpeechHandler()?.postMessage({ action: "cancel" });
    if (activeNative === this) activeNative = null;
  }

  private handle(event: NativeSpeechEvent): void {
    if (event.type === "level") {
      setSpeechLevel(event.level);
    } else if (event.type === "partial" || event.type === "final") {
      const result = Object.assign([{ transcript: event.text }], { isFinal: event.type === "final" });
      this.onresult?.({ resultIndex: 0, results: [result] });
    } else if (event.type === "error") {
      activeNative = null;
      this.onerror?.({ error: event.message });
    } else {
      activeNative = null;
      this.onend?.();
    }
  }
}

/**
 * The constructor when dictation is possible, else null: the iPhone app's bridge first, then
 * the browser's Web Speech API. Safe to call on the server.
 */
export function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  if (typeof window === "undefined") return null;
  if (isNativeSpeech()) return NativeSpeechRecognition;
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
