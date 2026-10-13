"use client";

import { useEffect, useRef, useState } from "react";
import { isApiError } from "@/lib/api/client";
import { takeLinkToken } from "@/lib/auth/linkToken";

export type EmailLinkState =
  | { kind: "working" }
  | { kind: "done" }
  /** `code`: the API code (`invalid_token`, `email_taken`, `network_error`, ...) or `missing_token`. */
  | { kind: "failed"; code: string };

/**
 * Runs `action` once with the token of an emailed link (`#token=...`), which is read and cleared
 * from the address bar on the first run (`takeLinkToken`). The ref guard keeps React's
 * development double-effect from sending the single-use token twice. A link without a token is
 * `failed` with `missing_token`.
 */
export function useEmailLinkAction(action: (token: string) => Promise<void>): EmailLinkState {
  const [state, setState] = useState<EmailLinkState>({ kind: "working" });
  const started = useRef(false);
  const actionRef = useRef(action);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    const token = takeLinkToken();
    const run = token === null ? Promise.reject(new Error("missing_token")) : actionRef.current(token);
    run.then(
      () => setState({ kind: "done" }),
      (error: unknown) => {
        const code = isApiError(error) ? error.code : token === null ? "missing_token" : "unexpected";
        setState({ kind: "failed", code });
      },
    );
  }, []);

  return state;
}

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
