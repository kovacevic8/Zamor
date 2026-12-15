"use client";

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import {
  getSpeechRecognitionCtor,
  isNativeSpeech,
  setSpeechLevel,
  transcriptFrom,
  type SpeechRecognitionLike,
} from "@/lib/speech";

type Options = {
  /** Called when a dictation starts, so the caller can remember the text it will append to. */
  onStart?: () => void;
  /** The cumulative transcript of the current dictation (final + interim), on every update. */
  onTranscript: (transcript: string) => void;
};

const noSubscription = () => () => {};
const isSupportedOnClient = () => getSpeechRecognitionCtor() !== null;
const isSupportedOnServer = () => false;

/**
 * Whether this browser can dictate. False on the server and during hydration (so both renders
 * match) and stays false when the browser has no Web Speech API implementation.
 */
export function useDictationSupported(): boolean {
  return useSyncExternalStore(noSubscription, isSupportedOnClient, isSupportedOnServer);
}

/** Browser dictation through the Web Speech API. See `useDictationSupported` for `supported`. */
export function useSpeechRecognition({ onStart, onTranscript }: Options) {
  const supported = useDictationSupported();
  const [listening, setListening] = useState(false);
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const handlersRef = useRef({ onStart, onTranscript });

  useEffect(() => {
    handlersRef.current = { onStart, onTranscript };
  }, [onStart, onTranscript]);

  useEffect(
    () => () => {
      recognitionRef.current?.abort();
      recognitionRef.current = null;
    },
    [],
  );

  const start = useCallback(() => {
    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor || recognitionRef.current) return;
    const recognition = new Ctor();
    recognition.lang = typeof navigator !== "undefined" && navigator.language ? navigator.language : "en-US";
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.onresult = (event) => {
      // A browser reports no microphone level: each new piece of speech moves the wave instead.
      if (!isNativeSpeech()) setSpeechLevel(0.7);
      handlersRef.current.onTranscript(transcriptFrom(event.results));
    };
    const finish = () => {
      recognitionRef.current = null;
      setListening(false);
    };
    recognition.onerror = finish;
    recognition.onend = finish;
    recognitionRef.current = recognition;
    try {
      handlersRef.current.onStart?.();
      recognition.start();
      setListening(true);
    } catch {
      finish();
    }
  }, []);

  const stop = useCallback(() => {
    recognitionRef.current?.stop();
  }, []);

  const toggle = useCallback(() => {
    if (recognitionRef.current) stop();
    else start();
  }, [start, stop]);

  return { supported, listening, start, stop, toggle };
}
