"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { isApiError } from "@/lib/api/client";
import { takeLinkToken } from "@/lib/auth/linkToken";

export type EmailLinkState =
  /** The token is being read from the address bar (first render, before effects). */
  | { kind: "reading" }
  /** A token is in memory; nothing is sent until the athlete taps the button. */
  | { kind: "ready" }
  | { kind: "working" }
  | { kind: "done" }
  /** `code`: the API code (`invalid_token`, `email_taken`, `network_error`, ...) or `missing_token`. */
  | { kind: "failed"; code: string };

/** The token of the current page's emailed link, read once after mount (null: none, undefined: not read yet). */
export function useLinkToken(): string | null | undefined {
  const [token, setToken] = useState<string | null | undefined>(undefined);
  const started = useRef(false);
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    const value = takeLinkToken();
    void Promise.resolve().then(() => setToken(value));
  }, []);
  return token;
}

/**
 * An emailed link that acts only on an explicit tap (`confirm`), never on page open: mail
 * scanners can open links and run page scripts. The token is read from the fragment once and
 * cleared from the address bar on mount (`useLinkToken`) and kept in memory; a link without one
 * is `failed` with `missing_token`. `confirm` sends it at most once at a time.
 */
export function useEmailLinkAction(action: (token: string) => Promise<void>): {
  state: EmailLinkState;
  confirm: () => void;
} {
  const token = useLinkToken();
  const [result, setResult] = useState<EmailLinkState | null>(null);
  const actionRef = useRef(action);
  const inFlight = useRef(false);

  useEffect(() => {
    actionRef.current = action;
  }, [action]);

  const confirm = useCallback(() => {
    if (!token || inFlight.current) return;
    inFlight.current = true;
    setResult({ kind: "working" });
    actionRef.current(token).then(
      () => setResult({ kind: "done" }),
      (error: unknown) => setResult({ kind: "failed", code: isApiError(error) ? error.code : "unexpected" }),
    ).finally(() => {
      inFlight.current = false;
    });
  }, [token]);

  let state: EmailLinkState;
  if (result) state = result;
  else if (token === undefined) state = { kind: "reading" };
  else if (token === null) state = { kind: "failed", code: "missing_token" };
  else state = { kind: "ready" };
  return { state, confirm };
}
